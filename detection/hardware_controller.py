"""Hardware abstraction for Raspberry Pi GPIO relays + 16x2 I2C LCD with PC simulation fallback."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from detection.config import DetectorConfig

logger = logging.getLogger("crop_protection.hardware")


class BaseHardwareController(ABC):
    """Interface for controlling field deterrents (horn, electric fence, strobe) and LCD."""

    @abstractmethod
    def display_lcd(self, line1: str, line2: str) -> None:
        """Update the 16x2 LCD display."""

    @abstractmethod
    def set_relays(self, *, horn: bool, electric_fence: bool, light: bool) -> None:
        """Set relay output states."""

    def activate_deterrents(self, animal_type: str, *, is_bird: bool) -> None:
        self.display_lcd(f"ALERT:{animal_type[:10].upper()}", "FENCE+HORN ON" if not is_bird else "HORN+LIGHT ON")
        self.set_relays(horn=True, electric_fence=not is_bird, light=True)

    def reset_monitoring(self) -> None:
        self.set_relays(horn=False, electric_fence=False, light=False)
        self.display_lcd("System Active", "Monitoring Field")

    @abstractmethod
    def cleanup(self) -> None:
        """Release GPIO / I2C resources cleanly."""


class SimulatedHardwareController(BaseHardwareController):
    """Cross-platform simulator used on Windows/macOS/Linux PCs without GPIO hardware."""

    def __init__(self, config: DetectorConfig) -> None:
        self.config = config
        self.lcd_lines: tuple[str, str] = ("System Active", "Monitoring Field")
        self.relay_state: dict[str, bool] = {
            "horn": False,
            "electric_fence": False,
            "light": False,
        }
        logger.info("Initialized SimulatedHardwareController (PC/Demo mode)")

    def display_lcd(self, line1: str, line2: str) -> None:
        self.lcd_lines = (line1[:16], line2[:16])
        logger.info("[SIM LCD] | %-16s | %-16s |", self.lcd_lines[0], self.lcd_lines[1])

    def set_relays(self, *, horn: bool, electric_fence: bool, light: bool) -> None:
        self.relay_state = {
            "horn": horn,
            "electric_fence": electric_fence,
            "light": light,
        }
        logger.info(
            "[SIM GPIO] Horn(GPIO%d)=%s | Fence(GPIO%d)=%s | Light(GPIO%d)=%s",
            self.config.horn_relay_pin,
            "HIGH" if horn else "LOW",
            self.config.fence_relay_pin,
            "HIGH" if electric_fence else "LOW",
            self.config.light_relay_pin,
            "HIGH" if light else "LOW",
        )

    def cleanup(self) -> None:
        self.reset_monitoring()
        logger.info("[SIM GPIO] Cleanup complete")


class RaspberryPiHardwareController(BaseHardwareController):
    """Real Raspberry Pi 4 GPIO relay + 16x2 I2C LCD controller."""

    def __init__(self, config: DetectorConfig) -> None:
        import RPi.GPIO as GPIO  # type: ignore[import-not-found]

        self.GPIO = GPIO
        self.config = config
        self.GPIO.setmode(GPIO.BCM)
        self.GPIO.setwarnings(False)

        for pin in (config.horn_relay_pin, config.fence_relay_pin, config.light_relay_pin):
            self.GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

        self._lcd = None
        try:
            from RPLCD.i2c import CharLCD  # type: ignore[import-not-found]

            self._lcd = CharLCD("PCF8574", config.lcd_i2c_address, cols=16, rows=2)
        except Exception as exc:
            logger.warning("16x2 I2C LCD not initialized (%s); continuing without LCD", exc)

        self.reset_monitoring()
        logger.info("Initialized RaspberryPiHardwareController on BCM GPIO")

    def display_lcd(self, line1: str, line2: str) -> None:
        if self._lcd is None:
            return
        try:
            self._lcd.clear()
            self._lcd.write_string(line1[:16].ljust(16))
            self._lcd.cursor_pos = (1, 0)
            self._lcd.write_string(line2[:16].ljust(16))
        except Exception as exc:
            logger.warning("LCD update error: %s", exc)

    def set_relays(self, *, horn: bool, electric_fence: bool, light: bool) -> None:
        self.GPIO.output(self.config.horn_relay_pin, self.GPIO.HIGH if horn else self.GPIO.LOW)
        self.GPIO.output(
            self.config.fence_relay_pin, self.GPIO.HIGH if electric_fence else self.GPIO.LOW
        )
        self.GPIO.output(self.config.light_relay_pin, self.GPIO.HIGH if light else self.GPIO.LOW)

    def cleanup(self) -> None:
        self.reset_monitoring()
        if self._lcd is not None:
            try:
                self._lcd.close(clear=True)
            except Exception:
                pass
        self.GPIO.cleanup()


def create_hardware_controller(config: DetectorConfig) -> BaseHardwareController:
    mode = config.hardware_mode.lower()
    if mode == "sim":
        return SimulatedHardwareController(config)
    if mode == "rpi":
        return RaspberryPiHardwareController(config)
    try:
        import RPi.GPIO  # noqa: F401  # type: ignore[import-not-found]

        return RaspberryPiHardwareController(config)
    except ImportError:
        return SimulatedHardwareController(config)
