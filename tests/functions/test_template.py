"""Tests for TemplateFunction using yaml definitions."""

import pytest

# Import Tools and test helpers
from custom_components.extended_openai_conversation_fork.functions import (
    TemplateFunction,
)
from homeassistant.core import State
from homeassistant.helpers.template import Template
from tests.helpers import prepare_function_tool_from_yaml


class TestTemplateFunctionYaml:
    """Test TemplateFunction using yaml definitions."""

    @pytest.fixture
    def function(self):
        """Create TemplateFunction instance."""
        return TemplateFunction()

    async def test_execute_template_from_yaml(
        self, hass, function, exposed_entities, llm_context
    ):
        """Test template execution from yaml definition."""
        # Load function from yaml
        function_tool = prepare_function_tool_from_yaml("template_example.yaml")
        function_config = function_tool["function"]

        # Mock sensor states for energy monitoring
        def mock_states_get(entity_id):
            states_map = {
                "sensor.house_power": State("sensor.house_power", "1500"),
                "sensor.daily_energy": State("sensor.daily_energy", "12.5"),
            }
            return states_map.get(entity_id)

        hass.states.get = mock_states_get

        # Arguments based on yaml spec parameters
        arguments = {"show_cost": True}

        result = await function.execute(
            hass, function_config, arguments, llm_context, exposed_entities
        )

        # Should return formatted energy summary
        assert "1500" in result or "1500.0" in result  # Power consumption
        assert "12.5" in result  # Daily energy
        assert "$" in result or "1.5" in result  # Cost (12.5 * 0.12 = 1.5)

    async def test_template_without_cost(
        self, hass, function, exposed_entities, llm_context
    ):
        """Test template without cost calculation."""
        function_tool = prepare_function_tool_from_yaml("template_example.yaml")
        function_config = function_tool["function"]

        # Mock sensor states
        def mock_states_get(entity_id):
            states_map = {
                "sensor.house_power": State("sensor.house_power", "800"),
                "sensor.daily_energy": State("sensor.daily_energy", "5.0"),
            }
            return states_map.get(entity_id)

        hass.states.get = mock_states_get

        arguments = {"show_cost": False}
        result = await function.execute(
            hass, function_config, arguments, llm_context, exposed_entities
        )

        # Should not include cost when show_cost is False
        assert "800" in result or "800.0" in result
        assert "5.0" in result or "5" in result

    async def test_template_context_is_namespaced(self, hass, function, llm_context):
        """Expose request context without shadowing function arguments."""
        llm_context.device_id = "device-123"
        entities = [{"entity_id": "light.living_room"}]
        arguments = {
            "current_device_id": "argument-device",
            "exposed_entities": "argument-entities",
        }
        function_config = {
            "value_template": Template(
                "{{ extended_openai_context.current_device_id }}|"
                "{{ current_device_id }}|"
                "{{ extended_openai_context.exposed_entities[0].entity_id }}|"
                "{{ exposed_entities }}",
                hass,
            )
        }

        result = await function.execute(
            hass, function_config, arguments, llm_context, entities
        )

        assert (
            result == "device-123|argument-device|light.living_room|argument-entities"
        )
        assert arguments == {
            "current_device_id": "argument-device",
            "exposed_entities": "argument-entities",
        }

    async def test_template_context_collision_preserves_argument(
        self, hass, function, llm_context, exposed_entities
    ):
        """Keep an explicit function argument with the namespace name."""
        arguments = {"extended_openai_context": {"current_device_id": "argument"}}
        function_config = {
            "value_template": Template(
                "{{ extended_openai_context.current_device_id }}", hass
            )
        }

        result = await function.execute(
            hass, function_config, arguments, llm_context, exposed_entities
        )

        assert result == "argument"
        assert arguments == {
            "extended_openai_context": {"current_device_id": "argument"}
        }

    async def test_template_context_is_per_call(self, hass, function, llm_context):
        """Use each call's context, including absent device and entities."""
        function_config = {
            "value_template": Template(
                "{{ extended_openai_context.current_device_id }}|"
                "{{ extended_openai_context.exposed_entities | length }}",
                hass,
            )
        }
        llm_context.device_id = "first-device"
        first = await function.execute(
            hass, function_config, {}, llm_context, [{"entity_id": "light.test"}]
        )
        second = await function.execute(hass, function_config, {}, None, [])

        assert first == "first-device|1"
        assert second == "None|0"
