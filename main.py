import time
import paho.mqtt.client as mqtt
from topics import build_registry
from mqtt_service import MqttService

def main():
    registry = build_registry()
    
    # 解決建議 1：將協議參數化，可根據環境切換為 mqtt.MQTTv311
    mqtt_svc = MqttService(
        host="127.0.0.1", 
        port=1883, 
        registry=registry,
        protocol=mqtt.MQTTv5  # 若 Broker 較舊請改為 mqtt.MQTTv311
    )

    def handle_uav_data(name, data):
        print(f"[Received] {name}: {data}")

    mqtt_svc.on_data_received = handle_uav_data
    mqtt_svc.start()

    try:
        while True:
            # 解決建議 3：處理發送失敗的情境
            success = mqtt_svc.publish("send_command", {"cmd": "PING", "ts": int(time.time())})
            if not success:
                print("!!! Warning: Command failed to publish. Check connection.")
            
            time.sleep(5)
    except KeyboardInterrupt:
        mqtt_svc.stop()

if __name__ == "__main__":
    main()