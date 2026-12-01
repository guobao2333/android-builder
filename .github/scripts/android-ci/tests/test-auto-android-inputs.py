#!/usr/bin/env python3
"""Regression tests ensuring auto.yml exposes and forwards native Android CI inputs."""

from __future__ import annotations

import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[4]
ANDROID_WORKFLOW = ROOT / ".github/workflows/android.yml"
AUTO_WORKFLOW = ROOT / ".github/workflows/auto.yml"

FORWARDED_ANDROID_INPUTS = (
    "submodules",
    "module",
    "build_flavor",
    "build_type",
    "build_options",
    "signing",
    "pre_build_command",
    "ci_compat_command",
    "go_version",
    "build_test",
    "upload_release",
    "os_version",
    "jdk_version",
    "ndk_version",
    "gradle_version",
)


def dispatch_inputs(source: str) -> dict[str, str]:
    lines = source.splitlines()
    start = lines.index("  workflow_dispatch:")
    inputs_index = lines.index("    inputs:", start)
    result: dict[str, str] = {}
    current_name: str | None = None
    current_lines: list[str] = []

    for line in lines[inputs_index + 1:]:
        if line and not line.startswith("      ") and len(line) - len(line.lstrip()) <= 4:
            break
        match = re.match(r"^      ([A-Za-z0-9_-]+):\s*$", line)
        if match:
            if current_name is not None:
                result[current_name] = "\n".join(current_lines)
            current_name = match.group(1)
            current_lines = [line]
        elif current_name is not None:
            current_lines.append(line)

    if current_name is not None:
        result[current_name] = "\n".join(current_lines)
    return result


def property_value(block: str, key: str) -> str | None:
    match = re.search(rf"^\s{{8}}{re.escape(key)}:\s*(.*?)\s*$", block, re.MULTILINE)
    if not match:
        return None
    return match.group(1).strip().strip("'\"")


def option_values(block: str) -> list[str]:
    inline = re.search(r"^\s{8}options:\s*\[(.*?)\]\s*$", block, re.MULTILINE)
    if inline:
        return re.findall(r"""['"]([^'"]+)['"]""", inline.group(1))

    options_start = re.search(r"^\s{8}options:\s*$", block, re.MULTILINE)
    if not options_start:
        return []
    tail = block[options_start.end():]
    return re.findall(r"^\s{10}-\s*['\"]?([^'\"\n]+?)['\"]?\s*$", tail, re.MULTILINE)


def android_job_body(source: str) -> str:
    match = re.search(r"^  android:\s*$([\s\S]*?)(?=^  [A-Za-z0-9_-]+:\s*$|\Z)", source, re.MULTILINE)
    if not match:
        raise AssertionError("Auto workflow does not define the Android adapter job.")
    return match.group(1)


class AutoAndroidInputsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.android_source = ANDROID_WORKFLOW.read_text(encoding="utf-8")
        cls.auto_source = AUTO_WORKFLOW.read_text(encoding="utf-8")
        cls.android_inputs = dispatch_inputs(cls.android_source)
        cls.auto_inputs = dispatch_inputs(cls.auto_source)

    def test_auto_exposes_every_native_android_dispatch_input(self) -> None:
        missing = sorted(set(self.android_inputs) - set(self.auto_inputs))
        self.assertEqual([], missing, f"Auto Android is missing native Android inputs: {missing}")

    def test_auto_and_android_keep_shared_input_defaults_and_choices_aligned(self) -> None:
        for name in ("build_type", "os_version", "jdk_version", "ndk_version", "gradle_version"):
            with self.subTest(input=name):
                native = self.android_inputs[name]
                automatic = self.auto_inputs[name]
                self.assertEqual(property_value(native, "type"), property_value(automatic, "type"))
                self.assertEqual(property_value(native, "default"), property_value(automatic, "default"))
                self.assertEqual(option_values(native), option_values(automatic))

        for name in ("build_options", "signing", "pre_build_command", "ci_compat_command",
                     "go_version", "build_test", "upload_release"):
            with self.subTest(input=name):
                self.assertEqual(
                    property_value(self.android_inputs[name], "default"),
                    property_value(self.auto_inputs[name], "default"),
                )

    def test_android_adapter_receives_every_shared_android_input(self) -> None:
        body = android_job_body(self.auto_source)
        for name in FORWARDED_ANDROID_INPUTS:
            with self.subTest(input=name):
                self.assertRegex(
                    body,
                    rf"(?m)^      {re.escape(name)}:\s*\$\{{\{{\s*inputs\.{re.escape(name)}\s*\}}\}}$",
                )

    def test_both_android_workflows_offer_windows_runners(self) -> None:
        for workflow, inputs in (("android", self.android_inputs), ("auto", self.auto_inputs)):
            with self.subTest(workflow=workflow):
                runners = option_values(inputs["os_version"])
                self.assertIn("windows-latest", runners)
                self.assertIn("windows-2025", runners)
                self.assertIn("windows-2022", runners)

    def test_auto_rejects_aab_for_godot_instead_of_silently_exporting_apk(self) -> None:
        self.assertIn("inputs.build_type == 'aab'", self.auto_source)
        self.assertIn("The Godot adapter exports APK files only", self.auto_source)

    def test_compatibility_command_is_forwarded_to_android_adapter(self) -> None:
        self.assertIn("ci_compat_command: ${{ inputs.ci_compat_command }}", self.auto_source)
        self.assertIn("compatibility_command: ${{ inputs.ci_compat_command }}", self.android_source)


if __name__ == "__main__":
    unittest.main()
