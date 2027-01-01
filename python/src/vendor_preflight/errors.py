"""Stable, content-free errors. SPDX-License-Identifier: MIT."""
class InspectionError(ValueError):
    """An unsupported, unsafe or over-budget input; never means a clean file."""


def reject(code):
    raise InspectionError(code)
