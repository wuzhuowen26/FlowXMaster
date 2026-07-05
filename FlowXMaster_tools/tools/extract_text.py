import re
from typing import TypedDict
from pathlib import Path

import logging
import pdfplumber

from src.server import mcp


class PdfTextResult(TypedDict):
    """Result structure for extract_pdf_text tool."""
    status: str
    message: str
    extracted_text: str

# 解析pdf内容
@mcp.tool()
def extract_pdf_text(
        pdf_file_path: Path
) -> PdfTextResult:
    """
    Extracts and cleans text content from a PDF file.
    This tool is the first step
    in processing a research paper to extract CFD simulation conditions.
    Args:
        pdf_file_path (Path): The path to the input PDF file.
    Returns:
        PdfTextResult: A dictionary containing the extraction status,
                       a message, and the extracted text content.
    """
    if not pdf_file_path.exists():
        logging.error(f"PDF file not found: {pdf_file_path}")
        return {
            "status": "failure",
            "message": f"PDF file not found: {pdf_file_path}",
            "extracted_text": ""
        }
    if not pdf_file_path.is_file():
        logging.error(f"Provided path is not a file: {pdf_file_path}")
        return {
            "status": "failure",
            "message": f"Provided path is not a file: {pdf_file_path}",
            "extracted_text": ""
        }

    text_blocks = []
    try:
        logging.info(f"Starting PDF text extraction from: {pdf_file_path}")
        with pdfplumber.open(pdf_file_path) as pdf:
            for i, page in enumerate(pdf.pages):
                # Define effective text area (in points)
                bbox = (
                    50,  # left margin
                    50,  # top margin (skip header)
                    page.width - 50,  # right margin
                    page.height - 50  # bottom margin (skip footer)
                )

                # Create filter function to crop page content
                crop_filter = lambda obj: (
                        obj["x0"] >= bbox[0] and
                        obj["top"] >= bbox[1] and
                        obj["x1"] <= bbox[2] and
                        obj["bottom"] <= bbox[3]
                )

                # Apply area filtering
                cropped_page = page.filter(crop_filter)

                # Optimize text extraction parameters
                text = cropped_page.extract_text(
                    layout=True,
                    x_tolerance=3,
                    y_tolerance=2,
                    keep_blank_chars=False,
                    extra_attrs=["size", "fontname"]
                )

                # Clean text using the helper function
                cleaned_text = _clean_text_for_pdf_extraction(text, page_number=i + 1)
                if cleaned_text:
                    text_blocks.append(cleaned_text)
                logging.debug(f"Extracted and cleaned text from page {i + 1}.")

        full_extracted_text = "\n".join(text_blocks)
        if not full_extracted_text.strip():  # Check if extracted text is empty after stripping whitespace
            logging.warning(
                f"No meaningful text extracted from {pdf_file_path}. The PDF might be image-based or heavily formatted.")
            return {
                "status": "partial_success",
                "message": "PDF processed, but no significant text content was extracted. It might be an image-only PDF.",
                "extracted_text": ""
            }
        logging.info(f"Successfully extracted text from {len(pdf.pages)} pages of {pdf_file_path}.")
        return {
            "status": "success",
            "message": "PDF text extracted successfully.",
            "extracted_text": full_extracted_text
        }
    except pdfplumber.PDFSyntaxError as e:
        logging.error(f"PDF syntax error in {pdf_file_path}: {e}")
        return {
            "status": "failure",
            "message": f"PDF syntax error: {e}. Please check the PDF file.",
            "extracted_text": ""
        }
    except Exception as e:
        logging.exception(f"An unexpected error occurred during PDF text extraction from {pdf_file_path}.")
        return {
            "status": "failure",
            "message": f"An unexpected error occurred during PDF text extraction: {e}",
            "extracted_text": ""
        }

#==============================================================================
# Helper functions
#==============================================================================

def _clean_text_for_pdf_extraction(text: str, page_number: int) -> str:
    """
    Performs multi-stage text cleaning on extracted PDF text.
    This function is adapted from the provided CFDCaseExtractor.clean_text method.

    Args:
        text (str): The raw text extracted from a PDF page.
        page_number (int): The page number from which the text was extracted.
    Returns:
        str: The cleaned text, with page metadata added.
    """
    # Stage 1: Merge hyphenated words broken by newline
    text = re.sub(r'(?<=\w)-\n(?=\w)', '', text)

    # Stage 2: Handle numbers and units broken by newline
    text = re.sub(r'\n(?=\d+\s*[A-Za-z]{1,3}\b)', ' ', text)

    # Stage 3: Remove isolated page numbers (lines containing only digits and whitespace)
    text = re.sub(r'^\s*\d+\s*$', '', text, flags=re.MULTILINE)

    # Stage 4: Compress excessive whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)  # Multiple newlines compressed to two
    text = re.sub(r'[ \t]{2,}', ' ', text)  # Multiple spaces/tabs compressed to one

    # Stage 5: Filter out very short lines (often chart labels or noise)
    lines = [line.strip() for line in text.split('\n') if len(line.strip()) > 3]

    # Add page metadata
    return f"Page {page_number}:\n" + "\n".join(lines) if lines else ""