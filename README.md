# MQTT Service Demo

這是一個使用 `paho-mqtt` 封裝的 MQTT Client 範例，重點在：
- Topic 樣板註冊 (publish)
- Topic 解析器註冊 (subscribe)
- 事件回調處理 (on_data_received)

## 專案結構
- `mqtt_service.py`: MQTT Client 封裝、TopicRegistry 與資料解析/發送流程
- `topics.py`: 註冊 publish/subscribe 的 topic 與 payload 規格
- `main.py`: 範例入口，連線、接收並定時發送指令

## 需求
- Python 3.8+
- MQTT Broker (預設 `127.0.0.1:1883`)

## 安裝
```bash
pip install -r requirements.txt
```

## 快速執行
```bash
python main.py
```

啟動後會：
- 連線 Broker
- 訂閱 `topics.py` 中定義的所有 subscribe topics
- 每 5 秒 publish `send_command` 到 `uav/command`

## 設定說明
在 `main.py` 中可調整：
- Broker 位置：`host` / `port`
- 協議版本：`protocol=mqtt.MQTTv5` 或 `mqtt.MQTTv311`

## 使用方式概覽
1) 在 `topics.py` 定義 publish 樣板與 subscribe 解析器  
2) 用 `build_registry()` 產生 `TopicRegistry`  
3) 初始化 `MqttService` 並指定 `on_data_received` callback  
4) 呼叫 `start()` 開始連線，使用 `publish()` 發送  

## Topic 定義
位於 `topics.py` 的 `build_registry()`：
- Publish
  - `send_command` -> topic `uav/command`
  - payload: `{"cmd": ..., "ts": ...}`
- Subscribe
  - `uav_status` -> topic `uav/status`
  - `uav_telemetry` -> topic `uav/telemetry`

## Publish 樣板說明
`PublishTemplate` 會將 `payload_template` 與 `params` 合併後送出：
```python
PublishTemplate(
    name="send_command",
    topic="uav/command",
    payload_template={"cmd": None, "ts": None},
    qos=1
)
```

呼叫：
```python
mqtt_svc.publish("send_command", {"cmd": "PING", "ts": 1710000000})
```

會送出：
```json
{"cmd":"PING","ts":1710000000}
```

## Subscribe 解析器說明
`SubscribeParser` 會將 payload JSON 轉成 dict：
```python
SubscribeParser(
    name="uav_status",
    topic="uav/status",
    qos=1
)
```

收到後會呼叫：
```python
def handle_uav_data(name, data):
    print(f"[Received] {name}: {data}")
```

其中：
- `name` 是 parser 名稱 (例如 `uav_status`)
- `data` 是解析後的 payload dict

## 功能測試 (建議流程)
假設你的 Broker 在 `127.0.0.1:1883`：
1) 監看訊息
```bash
mosquitto_sub -h 127.0.0.1 -p 1883 -t 'uav/#' -v
```

2) 啟動程式
```bash
python main.py
```

3) 手動送一筆回測
```bash
mosquitto_pub -h 127.0.0.1 -p 1883 -t 'uav/status' -m '{"state":"OK","ts":123}'
```

## 錯誤與除錯
- 連線失敗：確認 broker 是否啟動、host/port 是否正確
- 收不到訊息：確認 topic 是否匹配、QoS 是否一致
- JSON 解析失敗：payload 必須是合法 JSON

## 限制與備註
- 預設未啟用 TLS/帳密
- `mqtt_service.py` 內已兼容 `paho-mqtt` v1/v2 的 callback API

## 函式詳細說明與範例
以下依檔案列出每個函式的用途、使用方式與範例。

### mqtt_service.py

#### PublishTemplate.render(params)
用途：把 `payload_template` 與 `params` 合併，輸出 `(topic, payload_json, qos)`。若提供 `renderer`，則以 `renderer(params)` 的結果為 payload。

範例：
```python
tpl = PublishTemplate(
    name="send_command",
    topic="uav/command",
    payload_template={"cmd": None, "ts": None},
    qos=1
)
topic, payload, qos = tpl.render({"cmd": "PING", "ts": 1710000000})
print(topic, payload, qos)
# uav/command {"cmd":"PING","ts":1710000000} 1
```

測試範例：
```python
def test_publish_template_render():
    tpl = PublishTemplate(
        name="send_command",
        topic="uav/command",
        payload_template={"cmd": None, "ts": None},
        qos=1
    )
    topic, payload, qos = tpl.render({"cmd": "PING", "ts": 1})
    assert topic == "uav/command"
    assert payload == '{"cmd":"PING","ts":1}'
    assert qos == 1
```

#### SubscribeParser.parse(payload_json)
用途：把 JSON 字串轉成 dict，若有 `parser` 則使用自訂解析流程。

範例：
```python
parser = SubscribeParser(name="uav_status", topic="uav/status")
data = parser.parse('{"state":"OK","ts":123}')
print(data)  # {"state":"OK","ts":123}
```

測試範例：
```python
def test_subscribe_parser_parse():
    parser = SubscribeParser(name="uav_status", topic="uav/status")
    data = parser.parse('{"state":"OK","ts":123}')
    assert data["state"] == "OK"
    assert data["ts"] == 123
```

#### TopicRegistry.register_publish(template)
用途：註冊 publish 樣板，供 `get_publish_data()` 取用。

範例：
```python
registry = TopicRegistry()
registry.register_publish(PublishTemplate(
    name="send_command",
    topic="uav/command",
    payload_template={"cmd": None, "ts": None},
    qos=1
))
```

測試範例：
```python
def test_register_publish():
    registry = TopicRegistry()
    registry.register_publish(PublishTemplate(
        name="send_command",
        topic="uav/command",
        payload_template={"cmd": None, "ts": None},
        qos=1
    ))
    assert "send_command" in registry.publish_templates
```

#### TopicRegistry.register_subscribe(parser)
用途：註冊 subscribe 解析器，供 `parse_incoming()` 匹配 topic 後解析。

範例：
```python
registry = TopicRegistry()
registry.register_subscribe(SubscribeParser(
    name="uav_status",
    topic="uav/status",
    qos=1
))
```

測試範例：
```python
def test_register_subscribe():
    registry = TopicRegistry()
    registry.register_subscribe(SubscribeParser(
        name="uav_status",
        topic="uav/status"
    ))
    assert "uav_status" in registry.subscribe_parsers
```

#### TopicRegistry.get_publish_data(name, params)
用途：依名稱取得 publish template，並產出 `(topic, payload_json, qos)`。若名稱不存在會丟 `KeyError`。

範例：
```python
registry = TopicRegistry()
registry.register_publish(PublishTemplate(
    name="send_command",
    topic="uav/command",
    payload_template={"cmd": None, "ts": None},
    qos=1
))
topic, payload, qos = registry.get_publish_data("send_command", {"cmd": "PING", "ts": 1})
```

測試範例：
```python
import pytest

def test_get_publish_data_success():
    registry = TopicRegistry()
    registry.register_publish(PublishTemplate(
        name="send_command",
        topic="uav/command",
        payload_template={"cmd": None, "ts": None},
        qos=1
    ))
    topic, payload, qos = registry.get_publish_data("send_command", {"cmd": "PING", "ts": 1})
    assert topic == "uav/command"
    assert payload == '{"cmd":"PING","ts":1}'
    assert qos == 1

def test_get_publish_data_missing():
    registry = TopicRegistry()
    with pytest.raises(KeyError):
        registry.get_publish_data("not_exists", {})
```

#### TopicRegistry.parse_incoming(topic, payload_json)
用途：依 topic 匹配已註冊的 parser，成功則回傳 `(parser_name, data)`，若找不到回傳 `(None, None)`，若解析失敗回傳 `(parser_name, None)`。

範例：
```python
registry = TopicRegistry()
registry.register_subscribe(SubscribeParser(
    name="uav_status",
    topic="uav/status"
))
name, data = registry.parse_incoming("uav/status", '{"state":"OK"}')
print(name, data)  # uav_status {'state': 'OK'}
```

測試範例：
```python
def test_parse_incoming_match():
    registry = TopicRegistry()
    registry.register_subscribe(SubscribeParser(
        name="uav_status",
        topic="uav/status"
    ))
    name, data = registry.parse_incoming("uav/status", '{"state":"OK"}')
    assert name == "uav_status"
    assert data["state"] == "OK"

def test_parse_incoming_not_found():
    registry = TopicRegistry()
    name, data = registry.parse_incoming("uav/unknown", '{"state":"OK"}')
    assert name is None and data is None
```

#### MqttService.start()
用途：連線 Broker 並啟動背景 loop。連線錯誤會記錄 log。

範例：
```python
mqtt_svc = MqttService(host="127.0.0.1", port=1883, registry=build_registry())
mqtt_svc.start()
```

測試範例（需可用的 broker）：
```python
def test_start_and_stop():
    mqtt_svc = MqttService(host="127.0.0.1", port=1883, registry=build_registry())
    mqtt_svc.start()
    mqtt_svc.stop()
```

#### MqttService.stop()
用途：停止背景 loop 並斷線。

範例：
```python
mqtt_svc.stop()
```

測試範例：
```python
def test_stop_without_exception():
    mqtt_svc = MqttService(host="127.0.0.1", port=1883, registry=build_registry())
    mqtt_svc.start()
    mqtt_svc.stop()
```

#### MqttService.publish(template_name, params)
用途：用已註冊的 publish template 發送訊息，成功回傳 `True`，失敗回傳 `False`。

範例：
```python
ok = mqtt_svc.publish("send_command", {"cmd": "PING", "ts": 1710000000})
print(ok)
```

測試範例（需可用的 broker）：
```python
def test_publish_success():
    mqtt_svc = MqttService(host="127.0.0.1", port=1883, registry=build_registry())
    mqtt_svc.start()
    ok = mqtt_svc.publish("send_command", {"cmd": "PING", "ts": 1})
    mqtt_svc.stop()
    assert ok is True
```

### topics.py

#### build_registry()
用途：建立並回傳 `TopicRegistry`，包含預設的 publish templates 與 subscribe parsers。

範例：
```python
registry = build_registry()
print(list(registry.publish_templates.keys()))
print(list(registry.subscribe_parsers.keys()))
```

測試範例：
```python
def test_build_registry():
    registry = build_registry()
    assert "send_command" in registry.publish_templates
    assert "uav_status" in registry.subscribe_parsers
    assert "uav_telemetry" in registry.subscribe_parsers
```

### main.py

#### main()
用途：啟動 MQTT 服務、註冊接收 callback、每 5 秒送出一次 `send_command`。

範例：
```python
if __name__ == "__main__":
    main()
```

測試範例（手動整合測試）：
1) `mosquitto_sub -h 127.0.0.1 -p 1883 -t 'uav/#' -v`  
2) `python main.py`  
3) `mosquitto_pub -h 127.0.0.1 -p 1883 -t 'uav/status' -m '{"state":"OK","ts":123}'`  
