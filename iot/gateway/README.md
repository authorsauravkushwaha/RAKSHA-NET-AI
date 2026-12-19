# In-vehicle edge gateway (the agent)
Reference: `vehicle/sdk/python/vehicle_sdk/agent.py` — `VehicleAgent` reads a
`SignalSource` (GPS/IMU, OBD-II/CAN), builds events via the shared contract, and
ships them over HTTPS or MQTT through an `OfflineQueue` (exponential back-off +
store-and-forward). Heartbeat: `POST /api/v1/sensors/heartbeat`.
