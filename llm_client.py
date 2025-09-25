"""
GLM-4.5 API客户端
"""

import requests
import json
import time
import logging
import re
from typing import Dict, Any, Optional, Union
from pydantic import BaseModel
from .config import GLM_CONFIG

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class GLMClient:
    """GLM-4.5 API客户端"""
    
    def __init__(self):
        self.api_url = GLM_CONFIG["api_url"] + "chat/completions"
        self.api_key = GLM_CONFIG["api_key"]
        self.model = GLM_CONFIG["model"]
        self.temperature = GLM_CONFIG["temperature"]
        self.max_tokens = GLM_CONFIG["max-completion-tokens"]
        self.timeout = GLM_CONFIG["timeout"]
        self.retry_count = GLM_CONFIG.get("retry_count", 3)
        self.base_delay = GLM_CONFIG.get("base_delay", 2)
        self.max_delay = GLM_CONFIG.get("max_delay", 30)
        self.batch_delay = GLM_CONFIG.get("batch_delay", 1.0)
        
    def _make_request(self, messages: list, retry_count: Optional[int] = None, guided_json: Optional[Union[str, dict, BaseModel]] = None) -> Optional[str]:
        """发送API请求"""
        if retry_count is None:
            retry_count = self.retry_count
        
        # 确保retry_count是正整数
        retry_count = max(1, retry_count or 3)
            
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        
        # 添加guided_json参数支持
        if guided_json is not None:
            if isinstance(guided_json, BaseModel):
                # 如果是Pydantic模型，转换为schema
                payload["guided_json"] = guided_json.model_json_schema()
            elif isinstance(guided_json, str):
                # 如果是字符串，尝试解析为JSON
                try:
                    payload["guided_json"] = json.loads(guided_json)
                except json.JSONDecodeError:
                    logger.warning("guided_json字符串无法解析为JSON，忽略该参数")
            elif isinstance(guided_json, dict):
                # 如果是字典，直接使用
                payload["guided_json"] = guided_json
            else:
                logger.warning(f"不支持的guided_json类型: {type(guided_json)}")
        
        for attempt in range(retry_count):
            try:
                logger.debug(f"尝试API请求，第 {attempt + 1}/{retry_count} 次")
                response = requests.post(
                    self.api_url,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout
                )
                
                if response.status_code == 200:
                    result = response.json()
                    if "choices" in result and len(result["choices"]) > 0:
                        logger.debug("API请求成功")
                        return result["choices"][0]["message"]["content"]
                    else:
                        logger.error(f"API响应格式错误: {result}")
                        return None
                else:
                    logger.warning(f"API请求失败，状态码: {response.status_code}, 响应: {response.text}")
                    # 对于客户端错误（4xx），不进行重试
                    if 400 <= response.status_code < 500:
                        logger.error("客户端错误，停止重试")
                        return None
                    
            except requests.exceptions.Timeout:
                logger.warning(f"API请求超时，重试 {attempt + 1}/{retry_count}")
                if attempt < retry_count - 1:  # 不在最后一次重试后睡眠
                    delay = min(self.base_delay * (2 ** attempt), self.max_delay)
                    logger.info(f"等待 {delay} 秒后重试...")
                    time.sleep(delay)
                
            except requests.exceptions.ConnectionError as e:
                logger.warning(f"连接错误，重试 {attempt + 1}/{retry_count}: {e}")
                if attempt < retry_count - 1:
                    delay = min(self.base_delay * (2 ** attempt), self.max_delay)
                    logger.info(f"等待 {delay} 秒后重试...")
                    time.sleep(delay)
                
            except Exception as e:
                logger.error(f"API请求异常: {e}")
                if attempt < retry_count - 1:
                    delay = min(self.base_delay, self.max_delay)
                    time.sleep(delay)
                
        logger.error(f"API请求失败，已重试 {retry_count} 次")
        return None
    
    def chat(self, prompt: str, system_prompt: Optional[str] = None, guided_json: Optional[Union[str, dict, BaseModel]] = None) -> Optional[str]:
        """发送聊天请求"""
        messages = []
        
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
            
        messages.append({"role": "user", "content": prompt})
        
        return self._make_request(messages, guided_json=guided_json)
    
    def structured_chat(self, prompt: str, json_schema: Union[str, dict, BaseModel], system_prompt: Optional[str] = None) -> Optional[dict]:
        """发送结构化聊天请求，返回解析后的JSON数据"""
        # 将json_schema包装到prompt中
        if json_schema:
            if isinstance(json_schema, BaseModel):
                schema_str = json.dumps(json_schema.model_json_schema(), ensure_ascii=False, indent=2)
            elif isinstance(json_schema, str):
                schema_str = json_schema
            elif isinstance(json_schema, dict):
                schema_str = json.dumps(json_schema, ensure_ascii=False, indent=2)
            else:
                schema_str = str(json_schema)
            
            enhanced_prompt = f"""{prompt}

请严格按照以下JSON格式返回结果，用```json包装：

{schema_str}

请确保返回的内容格式为：
```json
{{
  "字段名": "值"
}}
```"""
        else:
            enhanced_prompt = prompt
        
        result = self.chat(enhanced_prompt, system_prompt)
        if result:
            try:
                # 提取```json ... ```格式的JSON
                json_match = re.search(r'```json\s*\n(.*?)\n```', result, re.DOTALL)
                if json_match:
                    json_str = json_match.group(1).strip()
                    return json.loads(json_str)
                else:
                    # 如果没有找到```json格式，尝试直接解析
                    return json.loads(result.strip())
            except json.JSONDecodeError as e:
                logger.error(f"无法解析响应为JSON: {e}")
                logger.debug(f"原始响应: {result}")
                return None
        return None
        
    def analyze_batch(self, prompts: list, system_prompt: Optional[str] = None, guided_json: Optional[Union[str, dict, BaseModel]] = None) -> list:
        """批量分析"""
        results = []
        total = len(prompts)
        
        for i, prompt in enumerate(prompts):
            logger.info(f"处理第 {i+1}/{total} 条数据")
            
            try:
                result = self.chat(prompt, system_prompt, guided_json=guided_json)
                results.append(result)
                
                # 成功处理后的进度提示
                if result:
                    logger.info(f"第 {i+1} 条数据处理成功")
                else:
                    logger.warning(f"第 {i+1} 条数据处理失败")
                    
            except Exception as e:
                logger.error(f"处理第 {i+1} 条数据时出错: {e}")
                results.append(None)
            
            # 避免请求过于频繁，使用配置的延迟时间
            if i < total - 1:  # 不在最后一个请求后睡眠
                logger.debug(f"等待 {self.batch_delay} 秒...")
                time.sleep(self.batch_delay)
                
        success_count = sum(1 for r in results if r is not None)
        logger.info(f"批量处理完成: {success_count}/{total} 成功")
        return results
    
    def structured_analyze_batch(self, prompts: list, json_schema: Union[str, dict, BaseModel], system_prompt: Optional[str] = None) -> list:
        """批量结构化分析，返回解析后的JSON数据列表"""
        results = []
        total = len(prompts)
        
        for i, prompt in enumerate(prompts):
            logger.info(f"处理第 {i+1}/{total} 条数据")
            
            try:
                result = self.structured_chat(prompt, json_schema, system_prompt)
                results.append(result)
                
                # 成功处理后的进度提示
                if result:
                    logger.info(f"第 {i+1} 条数据处理成功")
                else:
                    logger.warning(f"第 {i+1} 条数据处理失败")
                    
            except Exception as e:
                logger.error(f"处理第 {i+1} 条数据时出错: {e}")
                results.append(None)
            
            # 避免请求过于频繁，使用配置的延迟时间
            if i < total - 1:  # 不在最后一个请求后睡眠
                logger.debug(f"等待 {self.batch_delay} 秒...")
                time.sleep(self.batch_delay)
                
        success_count = sum(1 for r in results if r is not None)
        logger.info(f"批量结构化处理完成: {success_count}/{total} 成功")
        return results
