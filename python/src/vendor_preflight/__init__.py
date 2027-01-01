"""VendorPreflight offline, read-only OOXML and supplied-text diagnostics."""
from .errors import InspectionError
from .xlsx import check_workbook
from .docx import check_document
from .msa import compare_msa_texts

__version__ = '1.0.0'
__all__ = ['InspectionError', 'check_workbook', 'check_document', 'compare_msa_texts']
