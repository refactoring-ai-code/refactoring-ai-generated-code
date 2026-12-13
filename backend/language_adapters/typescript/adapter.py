"""Route a TypeScript component through the pinned TypeScript/ESLint toolchain."""

from backend.language_adapters.javascript.adapter import analyze_ecmascript
from backend.language_adapters.router import Component


def analyze_component(component: Component, **context):
    if component.language != "TYPESCRIPT":
        raise ValueError("TypeScript adapter requires a TypeScript component")
    return analyze_ecmascript(component, **context)
