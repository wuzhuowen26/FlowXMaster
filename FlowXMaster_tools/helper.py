import re, subprocess
from typing import List, Optional, Dict
from pathlib import Path

#================================================================
# Create log summary
#================================================================

class LogSummarizer:
    """Log summarizer for extracting key information from log text"""
    
    # Error and warning keywords
    ERROR_WARNING_KEYWORDS = frozenset([
        "error", "fatal", "failed", "warning", "exception", 
        "returncode", "traceback", "critical"
    ])
    
    # Log phrases to exclude
    LOG_EXCLUSION_PHRASES = frozenset([
        "Checking faces in error :",
        "Displacement scaling for error reduction set to 0.",
        "--> FOAM Warning :",
        "trapFpe: Floating point exception trapping enabled (FOAM_SIGFPE).",
        "--> FOAM IOWarning :",
        "errorReduction",
        "Reached warning limit",
        "Detected ",
        " error faces",
        " Restoring neighbours of faces in error.",
        "These will be restored to their original faces.",
        "OpenFOAM",
        "| \/    M anipulation",
        "*---------------------------------------------------------------------------*/",
        "Build ", "Arch ", "Exec ", "Date ", "Host ", "PID ",
        "From Foam::fileName Foam::cwd_L()",
        "PWD is not the cwd()",
        "I/O ", "Case ", "nProcs :", "fileModificationChecking :",
        "allowSystemOperations :",
        "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //",
        "Initial memory", "Create mesh for time =", "VTK mesh topology:",
        "volScalar", "volVector", "Internal", "Boundary",
        "Wrote in ", "End: ", "| ========= ",
        "| \ /    O peration", "| \ /    A nd",
        "in file POSIX.C at line", "Time: "
    ])
    
    def __init__(self, max_summary_lines: int = 50, max_summary_chars: int = 1000):
        self.max_summary_lines = max_summary_lines
        self.max_summary_chars = max_summary_chars
    
    def _should_exclude_line(self, line: str) -> bool:
        # Check if line should be excluded based on exclusion phrases
        return any(phrase in line for phrase in self.LOG_EXCLUSION_PHRASES)
    
    def _contains_error_warning(self, line: str) -> bool:
        # Check if line contains error or warning keywords
        line_lower = line.lower()
        return any(keyword in line_lower for keyword in self.ERROR_WARNING_KEYWORDS)
    
    def _extract_error_lines(self, lines: List[str]) -> List[str]:
        # Extract lines containing errors or warnings
        error_lines = []
        for line in lines:
            if (self._contains_error_warning(line) and 
                not self._should_exclude_line(line)):
                error_lines.append(line)
        return error_lines
    
    def _get_last_lines(self, lines: List[str], error_lines: List[str]) -> List[str]:
        # Get last few lines from log (excluding already included error lines and exclusion phrases)
        if len(error_lines) >= self.max_summary_lines:
            return []
        
        remaining_slots = self.max_summary_lines - len(error_lines)
        error_lines_set = set(error_lines)
        last_lines = []
        
        # Iterate from end to beginning, get non-duplicate and non-excluded lines
        for line in reversed(lines):
            if len(last_lines) >= remaining_slots:
                break
            
            if (line not in error_lines_set and 
                not self._should_exclude_line(line) and
                line.strip()):  # Exclude empty lines
                last_lines.append(line)
        
        return list(reversed(last_lines))  # Restore correct order
    
    def _truncate_summary(self, summary: str) -> str:
        # Truncate summary based on character limit
        if len(summary) <= self.max_summary_chars:
            return summary
        
        # Find last complete line within character limit
        truncated = summary[:self.max_summary_chars]
        last_newline = truncated.rfind('\n')
        
        if last_newline != -1:
            truncated = truncated[:last_newline]
        
        return truncated + "\n... (Log summary truncated for brevity)"
    
    def create_summary(self, log_text: str) -> str:
        if not log_text.strip():
            return ""
        
        lines = log_text.splitlines()
        if not lines:
            return ""
        
        # Extract error and warning lines
        error_lines = self._extract_error_lines(lines)
        
        # Get last few lines
        last_lines = self._get_last_lines(lines, error_lines)
        
        # Assemble summary
        summary_parts = []
        
        if error_lines:
            summary_parts.extend(error_lines)
        
        if last_lines:
            if error_lines:  # Add separator if there are error lines
                summary_parts.append("--- Last Log Lines ---")
            summary_parts.extend(last_lines)
        
        if not summary_parts:
            return ""
        
        summary = "\n".join(summary_parts)
        return self._truncate_summary(summary).strip()


def create_log_summary(log_text: str, max_summary_lines: int = 50, max_summary_chars: int = 1000) -> str:
    """Convenience function for creating log summary"""
    summarizer = LogSummarizer(max_summary_lines, max_summary_chars)
    return summarizer.create_summary(log_text)


#================================================================
# Upload image
#================================================================

def upload_image_to_oss_and_get_url_dct(local_file_path: Path) -> Dict[str, Optional[str]]:
    """
    Upload a local file to OSS using dp-agent and return result with URL or error.

    Args:
        local_file_path (Path): Path to the local file to be uploaded.

    Returns:
        Dict[str, Optional[str]]: 
            - 'url': The uploaded URL, or None if failed.
            - 'message': Success or error message.
    """
    command = ["dp-agent", "artifact", "upload", "-s", "https", str(local_file_path)]
    
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False
        )
        full_output = result.stdout + result.stderr

        if result.returncode != 0:
            return {
                "url": None,
                "message": f"Upload failed with exit code {result.returncode}: {result.stderr.strip() or result.stdout}"
            }

        match = re.search(r'https?://[^\s]+', full_output)
        if match:
            url = match.group(0).strip()
            return {
                "url": url,
                "message": "Upload successful"
            }
        else:
            return {
                "url": None,
                "message": "Upload succeeded but no URL found in output. Check dp-agent output format."
            }

    except FileNotFoundError:
        return {
            "url": None,
            "message": "dp-agent command not found. Please ensure dp-agent is installed and in PATH."
        }
    except Exception as e:
        return {
            "url": None,
            "message": f"Unexpected error: {type(e).__name__}: {str(e)}"
        }
