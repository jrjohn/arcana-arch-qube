"""The stm32 profile reads the whole repository: Shared/ and every target, not the first target only."""
import pytest

from tests.static_rules import judge, state

SHARED = {
    "Shared/Inc/display/IDisplay.hpp": "class IDisplay {};\n",
    "Shared/Inc/view/Toast.hpp": '#include "IDisplay.hpp"\n',
    "Targets/a/Main/view/MainView.cpp": '#include "Toast.hpp"\n#include "SensorService.hpp"\n',
    "Targets/a/Main/service/SensorService.hpp": '#include "IDisplay.hpp"\n#include "Esp8266.hpp"\n',
    "Targets/a/Main/transport/wifi/Esp8266.hpp": "class Esp8266 {};\n",
}
GOOD = {**SHARED, "Targets/a/Main/view/MainView.cpp": '#include "Toast.hpp"\n'}


def test_layers_that_only_look_down_pass(tmp_path):
    assert state(judge(tmp_path, "layer-direction", "stm32", GOOD)) == "pass"


@pytest.mark.parametrize("path,include", [
    ("Targets/a/Main/service/SensorServiceImpl.cpp", "Toast.hpp"),         # service -> shared view code
    ("Targets/b/Main/command/GetCounterCommand.hpp", "SensorService.hpp"),  # not the first target
    ("Shared/Src/core/Log.cpp", "SensorService.hpp"),
    ("Targets/a/Main/core/SyslogAppender.hpp", "Esp8266.hpp")])
def test_an_include_of_a_higher_layer_is_reported(tmp_path, path, include):
    [v] = judge(tmp_path, "layer-direction", "stm32", {**GOOD, path: f'#include "{include}"\n'}).violations
    assert v.file == path


@pytest.mark.parametrize("folder", ["Targets/a/Core/Src", "Targets/a/Drivers/service", "Shared/Src/mbedtls/service"])
def test_generated_and_vendored_code_is_not_judged(tmp_path, folder):
    files = {**GOOD, f"{folder}/x.cpp": '#include "Toast.hpp"\n'}
    assert state(judge(tmp_path, "layer-direction", "stm32", files)) == "pass"
