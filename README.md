# zy-docs
## 前提

首先需要判断：

1.是否有docker

```cmd
docker info
docker image ls
```

2.是否具备python和pip（方便联网直接下载模型）

```cmd
pip list
```

3.查看挂载盘（模型很大，建议放在数据盘）

```cmd
df -h
```

4.看看机器有几张卡

```cmd
npu-smi info
```


## 模型下载

如果已经有python，则执行：

```cmd
pip install modelscope
```

然后在数据盘新建一个python脚本,就叫download.py，内容如下

```cmd
#模型下载
from modelscope import snapshot_download
model_dir = snapshot_download('Qwen/Qwen2.5-Coder-32B-Instruct'，cache_dir='(想将模型下载到哪里就下载到哪里)')
```

随后运行

python download.py

等待一段时间后，下载完成



## 获取docker镜像

```python
docker pull swr.cn-south-1.myhuaweicloud.com/ascendhub/mindie:1.0.RC3-800I-A2-arm64
```

## 详细官方文档（和之前比，这个文档好用了许多，完全可以一步一步跟着完成）

```cmd
https://www.hiascend.com/document/detail/zh/mindie/21RC1/quickstart/mindie-trip-0001.html
```

## 启动服务（由于新版本已经出现了变化，下面👇🏻部分现仅供参考，测试代码仍可以复用）

```python
制作一个文件：start-docker.sh
里面写入：
IMAGES_ID=$1
NAME=$2
if [ $# -ne 2 ]; then
    echo "error: need one argument describing your container name."
    exit 1
fi
docker run --name ${NAME} -it -d --net=host --shm-size=500g \
    --privileged=true \
    -w /home \
    --device=/dev/davinci_manager \
    --device=/dev/hisi_hdc \
    --device=/dev/devmm_svm \
    --entrypoint=bash \
    -v /usr/local/Ascend/driver:/usr/local/Ascend/driver \
    -v /usr/local/dcmi:/usr/local/dcmi \
    -v /usr/local/bin/npu-smi:/usr/local/bin/npu-smi \
    -v /usr/local/sbin:/usr/local/sbin \
    -v /home:/home \
    -v /tmp:/tmp \
    -v /usr/share/zoneinfo/Asia/Shanghai:/etc/localtime \
    -e http_proxy=$http_proxy \
    -e https_proxy=$https_proxy \
    ${IMAGES_ID}

然后启动这个sh文件
```

### 在启动server服务之前，需要修改启动的json文件，其中 # 部分需要注意（仅供参考，不过#标记的地方还是需要修改的）

***主要有坑是如下几点：***

- 配置关闭lts认证，关闭https，这样就可以直接走http请求到模型；
- 注意端口，建议修改模型服务端口
- 注意模型文件的权限问题！！！跟着教程走，一步都不能错！！！

```python
vim /usr/local/Ascend/mindie/latest/mindie-service/conf/config.json

！！！请注意模型本身的config.json的权限
```

```python
{
    "OtherParam" :
    {
        "ResourceParam" :
        {
            "cacheBlockSize" : 128
        },
        "LogParam" :
        {
            "logLevel" : "Info",
            "logPath" : "logs/mindservice.log"
        },
        "ServeParam" :
        {
            "ipAddress" : "127.0.0.1",
            "managementIpAddress" : "127.0.0.2",
            "port" : 1025,#############这里是端口
            "managementPort" : 1026,
            "maxLinkNum" : 1000,
            "httpsEnabled" : false,#################不要用https
            "tlsCaPath" : "security/ca/",
            "tlsCaFile" : ["ca.pem"],
            "tlsCert" : "security/certs/server.pem",
            "tlsPk" : "security/keys/server.key.pem",
            "tlsPkPwd" : "security/pass/mindie_server_key_pwd.txt",
            "tlsCrl" : "security/certs/server_crl.pem",
            "managementTlsCaFile" : ["management_ca.pem"],
            "managementTlsCert" : "security/certs/management_server.pem",
            "managementTlsPk" : "security/keys/management_server.key.pem",
            "managementTlsPkPwd" : "security/pass/management_mindie_server_key_pwd.txt",
            "managementTlsCrl" : "security/certs/management_server_crl.pem",
            "kmcKsfMaster" : "tools/pmt/master/ksfa",
            "kmcKsfStandby" : "tools/pmt/standby/ksfb",
            "multiNodesInferPort" : 1120,
            "interNodeTLSEnabled" : true,
            "interNodeTlsCaFile" : "security/ca/ca.pem",
            "interNodeTlsCert" : "security/certs/server.pem",
            "interNodeTlsPk" : "security/keys/server.key.pem",
            "interNodeTlsPkPwd" : "security/pass/mindie_server_key_pwd.txt",
            "interNodeKmcKsfMaster" : "tools/pmt/master/ksfa",
            "interNodeKmcKsfStandby" : "tools/pmt/standby/ksfb"
        }
    },
    "WorkFlowParam" :
    {
        "TemplateParam" :
        {
            "templateType" : "Standard",
            "templateName" : "Standard_llama"
        }
    },
    "ModelDeployParam" :
    {
        "engineName" : "mindieservice_llm_engine",
        "modelInstanceNumber" : 1,
        "tokenizerProcessNumber" : 16,
        "maxSeqLen" : 16384 ,#推理总长度，这个值必须大于等于实际传入的prompt长度+maxIterTimes
        "npuDeviceIds" : [[0,1]],#指定的卡，有几张卡就用几张
        "multiNodesInferEnabled" : false,
        "ModelParam" : [
            {
                "modelInstanceType" : "Standard",
                "modelName" : "qwen",#######模型名称，也就是最终api调用时的名字
                "modelWeightPath" : "/home/HwHiAiUser/lzy/Models/Qwen/Qwen2___5-14B-Instruct",############模型路径，请注意是容器内的
                "worldSize" : 2,
                "cpuMemSize" : 5,
                "npuMemSize" : 8,
                "backendType" : "atb",
                "pluginParams" : ""
            }
        ]
    },
    "ScheduleParam" :
    {
        "maxPrefillBatchSize" : 50,
        "maxPrefillTokens" : 8192,
        "prefillTimeMsPerReq" : 150,
        "prefillPolicyType" : 0,

        "decodeTimeMsPerReq" : 50,
        "decodePolicyType" : 0,

        "maxBatchSize" : 200,
        "maxIterTimes" : 8192,#表示最大迭代次数，也就是被允许的最大推理次数
        "maxPreemptCount" : 0,
        "supportSelectBatch" : false,
        "maxQueueDelayMicroseconds" : 5000
    }
}

```

### 启动(仅供参考)

```python
cd /opt/package
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source /usr/local/Ascend/nnal/atb/set_env.sh
source /usr/local/Ascend/mindie/set_env.sh
source /usr/local/Ascend/llm_model/set_env.sh

注：模型在启动服务前，参数需要修改成float16
#简单的启动模型测试
cd /usr/local/Ascend/llm_model
python examples/run_pa.py --model_path /home/HwHiAiUser/lzy/Models/Qwen/Qwen2___5-14B-Instruct

#server服务启动测试
export PYTHONPATH=/usr/local/Ascend/llm_model:$PYTHONPATH
cd /usr/local/Ascend/mindie/latest/mindie-service/
./bin/mindieservice_daemon

nohup ./bin/mindieservice_daemon > output.log 2>&1 &
```

### 关闭服务

```shell
使用安装用户登录安装节点，两种停止MindIE Server服务方式如下所示。
● 方式一（推荐）：使用后台进程方式启动服务。
– 使用kill命令停止进程。
kill {mindieservice_daemon 进程id}
– 或使用pkill命令停止进程。
pkill -9 mindieservice
● 方式二：以直接启动进程方式启动服务， 可以通过ctrl+c停止服务。
在启动服务终端下直接按ctrl+c组合键。
```

## 测试

测试server

```shell
curl "http://127.0.0.1:1025/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen",
    "messages": [
      {
        "role": "user",
        "content": "你好"
      }
    ],
    "max_tokens":512
  }'
```

或者用py调用

```python
from openai import OpenAI
import time
client = OpenAI(
  base_url = "http://127.0.0.1:1025/v1",
  api_key = "EMPTY"
)
t1=time.time()
completion = client.chat.completions.create(
    model="qwen",
    messages=[{"role":"user","content":"可以帮我写一篇睡前故事吗？越长越好"}],
    temperature=0.7,
    top_p=0.7,
    stream=False,
    max_tokens=1024
)


print(completion)
aa=completion.usage.completion_tokens
t2=time.time()
print(t2-t1)
print(aa)
print(aa/(t2-t1))
```

log路径

```python
/usr/local/Ascend/mindie/latest/mindie-service/logs/
```
