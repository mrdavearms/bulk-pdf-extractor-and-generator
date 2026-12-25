#!/usr/bin/env python3
"""
Combed Field Filler Module for Bulk PDF Generator v2.0
Handles splitting text into character-by-character fields.
"""

from typing import Dict
from models import PDFField


class CombedFieldFiller:
    """Fills combed (character-by-character) PDF fields."""

    def __init__(self, settings: Dict = None):
        """
        Initialize with optional settings.

        Settings:
            padding: bool - Pad fields with spaces (default: False)
            align: str - 'left' or 'right' alignment (default: 'left')
        """
        self.settings = settings or {}
        self.padding = self.settings.get('padding', False)
        self.align = self.settings.get('align', 'left')

    def fill_field(
        self,
        field: PDFField,
        text_value: str
    ) -> Dict[str, str]:
        """
        Fill a combed field by splitting text into individual characters.

        Args:
            field: PDFField object with combed metadata
            text_value: String to split (e.g., "John")

        Returns:
            Dict mapping field names to character values
            Example: {'First_Name[0]': 'J', 'First_Name[1]': 'o', ...}
        """
        if not field.is_combed:
            # Regular field - return as single value
            return {field.field_name: str(text_value)}

        if not field.combed_fields:
            # Single-field combed (PDF has comb property on one field).
            # Truncate to length and write to the original field name.
            text = str(text_value).strip()
            if field.length and len(text) > field.length:
                text = text[:field.length]
            return {field.field_name: text}

        # Clean and prepare text
        text = str(text_value).strip()

        # Use combed_fields count as the canonical capacity
        capacity = len(field.combed_fields) if field.combed_fields else (field.length or 0)

        # Truncate if too long
        if capacity and len(text) > capacity:
            text = text[:capacity]

        # Determine alignment
        if self.align == 'right' and capacity and len(text) < capacity:
            # Right-align by padding left
            text = text.rjust(capacity)
        elif self.padding and capacity and len(text) < capacity:
            # Pad with spaces to fill all boxes
            text = text.ljust(capacity)

        # Create field mapping
        field_values = {}

        # Fill each character box
        for idx, char in enumerate(text):
            if idx < len(field.combed_fields):
                field_name = field.combed_fields[idx]
                field_values[field_name] = char

        # Fill remaining boxes with empty string (or spaces if padding)
        for idx in range(len(text), capacity):
            if idx < len(field.combed_fields):
                field_name = field.combed_fields[idx]
                field_values[field_name] = ' ' if self.padding else ''

        return field_values

    def validate_overflow(
        self,
        field: PDFField,
        text_value: str
    ) -> Dict[str, object]:
        """
        Check if text will overflow a combed field.

        Args:
            field: PDFField object
            text_value: String to check

        Returns:
            Dict with validation info:
            {
                'is_valid': bool,
                'will_truncate': bool,
                'original_length': int,
                'field_length': int,
                'truncated_text': str (if applicable)
            }
        """
        text = str(text_value).strip()

        result = {
            'is_valid': True,
            'will_truncate': False,
            'original_length': len(text),
            'field_length': field.length if field.is_combed else None,
            'truncated_text': None
        }

        if not field.is_combed:
            # Not a combed field - no overflow possible
            return result

        capacity = len(field.combed_fields) if field.combed_fields else (field.length or 0)
        if capacity and len(text) > capacity:
            result['is_valid'] = False
            result['will_truncate'] = True
            result['truncated_text'] = text[:capacity]

        return result
