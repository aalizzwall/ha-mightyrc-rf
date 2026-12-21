"""Constants for the MightyRC RF Outlets integration."""

DOMAIN = "mightyrc_rf"

# BLE GATT UUIDs reverse-engineered from MightyRC v0.0.148
SERVICE_UUID = "0000ffc0-0000-1000-8000-00805f9b34fb"
CHAR_RF_CMD = "0000ffc1-0000-1000-8000-00805f9b34fb"
CHAR_NOTIFY = "0000ffc2-0000-1000-8000-00805f9b34fb"
CHAR_STATUS_KEEPER = "0000ffcb-0000-1000-8000-00805f9b34fb"

KEEPALIVE_INTERVAL = 30  # seconds
RECONNECT_DELAY = 10     # seconds

CONF_ADDRESS = "address"
CONF_OUTLETS = "outlets"
CONF_OUTLET_NAME = "name"
CONF_OUTLET_ADDR = "rf_addr"

DEFAULT_FIRST_ADDR = 0x123450

SERVICE_SEND_RF = "send_rf"
SERVICE_PAIR_OUTLET = "pair_outlet"
