import pytest

from llmrunplanner.domain import HrSensor
from llmrunplanner.ingest.fit import hr_sensor_from_messages


@pytest.mark.parametrize("key", ["antplus_device_type", "ble_device_type", "device_type"])
def test_strap_detected_via_each_key(key):
    messages = {"device_info_mesgs": [{"device_type": "gps"}, {key: "heart_rate"}]}
    assert hr_sensor_from_messages(messages, True) == HrSensor.CHEST_STRAP


def test_watch_only_is_optical():
    messages = {"device_info_mesgs": [{"device_type": "gps", "antplus_device_type": "bike_power"}]}
    assert hr_sensor_from_messages(messages, True) == HrSensor.OPTICAL


def test_no_device_info_with_hr_is_optical():
    assert hr_sensor_from_messages({}, True) == HrSensor.OPTICAL


def test_no_hr_gives_none_even_with_strap():
    messages = {"device_info_mesgs": [{"antplus_device_type": "heart_rate"}]}
    assert hr_sensor_from_messages(messages, False) is None
