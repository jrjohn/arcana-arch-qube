"""`#include "SensorService.hpp"` names no directory: the build finds it through its include paths.
Unresolved, it had no layer, so the layer rules passed on firmware without looking at its includes."""
import pytest

from tests.static_rules import judge, state

SERVICE = {"main/share/service/SensorService.hpp": "class SensorService {};\n"}
DRIVER = "main/share/driver/Bme280.hpp"


@pytest.mark.parametrize("include", ["SensorService.hpp", "service/SensorService.hpp", "../service/SensorService.hpp"])
def test_a_driver_including_a_service_is_found(tmp_path, include):
    res = judge(tmp_path, "layer-direction", "esp32", SERVICE | {DRIVER: f'#include "{include}"\n'})
    assert state(res) == "fail"


def test_downward_and_foreign_includes_pass(tmp_path):
    files = {"main/share/service/SensorService.hpp": '#include "Bme280.hpp"\n#include <cstdio>\n#include "esp_log.h"\n',
             DRIVER: "class Bme280 {};\n"}
    assert state(judge(tmp_path, "layer-direction", "esp32", files)) == "pass"


def test_a_header_beside_the_source_wins_and_an_ambiguous_one_is_left_open(tmp_path):
    two = {"main/share/service/Types.hpp": "", "main/share/driver/Types.hpp": ""}
    beside = two | {DRIVER: '#include "Types.hpp"\n'}
    assert state(judge(tmp_path / "beside", "layer-direction", "esp32", beside)) == "pass"
    elsewhere = two | {"main/share/driver/bus/Spi.hpp": '#include "Types.hpp"\n'}
    assert state(judge(tmp_path / "elsewhere", "layer-direction", "esp32", elsewhere)) == "pass"


def test_an_impl_included_by_name_is_found(tmp_path):
    files = {"main/share/service/impl/LedServiceImpl.hpp": "class LedServiceImpl {};\n",
             "main/share/service/SensorService.hpp": '#include "LedServiceImpl.hpp"\n'}
    assert state(judge(tmp_path, "impl-import-restriction", "esp32", files)) == "fail"
