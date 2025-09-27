"""Security validator for MongoDB pipelines and queries."""

import json
import re
from typing import Dict, Any, List, Optional
from app.config import FORBIDDEN_OPS, settings
from app.utils.logger import logger, security_logger


class PipelineValidator:
    """Validates MongoDB aggregation pipelines for security."""

    def __init__(self):
        self.forbidden_ops = FORBIDDEN_OPS
        self.max_stages = settings.MAX_PIPELINE_STAGES
        self.max_limit = settings.MAX_RESULT_LIMIT

    def validate_pipeline(self, pipeline: List[Dict[str, Any]]) -> tuple[bool, Optional[str]]:
        """
        Validate a MongoDB aggregation pipeline for security issues.

        Args:
            pipeline: The aggregation pipeline to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check if pipeline is a list
        if not isinstance(pipeline, list):
            return False, "Pipeline must be a list"

        # Clean pipeline (remove empty stages)
        pipeline = self._clean_pipeline(pipeline)

        # Check pipeline length
        if len(pipeline) > self.max_stages:
            return False, f"Pipeline exceeds maximum stages ({self.max_stages})"

        # Validate each stage
        for i, stage in enumerate(pipeline):
            is_valid, error = self._validate_stage(stage, i)
            if not is_valid:
                security_logger.warning(f"Invalid pipeline stage {i}: {error}")
                return False, error

        # Ensure pipeline has a limit
        if not self._has_limit_stage(pipeline):
            pipeline.append({"$limit": settings.DEFAULT_RESULT_LIMIT})
            logger.debug(f"Added default limit stage: {settings.DEFAULT_RESULT_LIMIT}")

        return True, None

    def _validate_stage(self, stage: Dict[str, Any], index: int) -> tuple[bool, Optional[str]]:
        """Validate a single pipeline stage."""
        if not isinstance(stage, dict):
            return False, f"Stage {index} must be a dictionary"

        # Check for forbidden operations
        stage_json = json.dumps(stage).lower()
        for forbidden_op in self.forbidden_ops:
            if forbidden_op.lower() in stage_json:
                return False, f"Forbidden operation '{forbidden_op}' detected in stage {index}"

        # Validate specific stages
        for operator, value in stage.items():
            # Check $limit values
            if operator == "$limit":
                if not isinstance(value, int) or value <= 0:
                    return False, f"Invalid $limit value in stage {index}"
                if value > self.max_limit:
                    return False, f"$limit exceeds maximum ({self.max_limit}) in stage {index}"

            # Check $skip values
            if operator == "$skip":
                if not isinstance(value, int) or value < 0:
                    return False, f"Invalid $skip value in stage {index}"

            # Validate $lookup
            if operator == "$lookup":
                is_valid, error = self._validate_lookup(value)
                if not is_valid:
                    return False, f"Invalid $lookup in stage {index}: {error}"

            # Validate $match
            if operator == "$match":
                is_valid, error = self._validate_match(value)
                if not is_valid:
                    return False, f"Invalid $match in stage {index}: {error}"

            # Validate $sort
            if operator == "$sort":
                if not isinstance(value, dict) or not value:
                    return False, f"Invalid or empty $sort in stage {index}"

        return True, None

    def _clean_pipeline(self, pipeline: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Clean pipeline by removing empty or invalid stages."""
        cleaned = []
        for stage in pipeline:
            if not isinstance(stage, dict):
                continue

            # Remove empty $sort stages
            if "$sort" in stage and (not stage["$sort"] or not isinstance(stage["$sort"], dict)):
                logger.debug("Removed empty $sort stage")
                continue

            # Remove empty $match stages
            if "$match" in stage and not stage["$match"]:
                logger.debug("Removed empty $match stage")
                continue

            cleaned.append(stage)

        return cleaned

    def _validate_lookup(self, lookup: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """Validate $lookup stage."""
        required_fields = ["from", "localField", "foreignField", "as"]
        for field in required_fields:
            if field not in lookup:
                return False, f"Missing required field '{field}' in $lookup"

        # Ensure 'from' is a valid collection
        if not isinstance(lookup.get("from"), str):
            return False, "Invalid 'from' collection in $lookup"

        return True, None

    def _validate_match(self, match: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """Validate $match stage."""
        # Check for potentially dangerous regex patterns
        match_str = json.dumps(match)
        if "$where" in match_str:
            return False, "$where is not allowed in $match"

        # Check for regex patterns that could cause ReDoS
        if "$regex" in match_str:
            for key, value in self._flatten_dict(match).items():
                if isinstance(value, dict) and "$regex" in value:
                    pattern = value.get("$regex", "")
                    if self._is_dangerous_regex(pattern):
                        return False, f"Potentially dangerous regex pattern: {pattern}"

        return True, None

    def _has_limit_stage(self, pipeline: List[Dict[str, Any]]) -> bool:
        """Check if pipeline has a $limit stage."""
        return any("$limit" in stage for stage in pipeline)

    def _flatten_dict(self, d: Dict, parent_key: str = '', sep: str = '.') -> Dict:
        """Flatten nested dictionary."""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(self._flatten_dict(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)

    def _is_dangerous_regex(self, pattern: str) -> bool:
        """Check if regex pattern could cause ReDoS (Regular Expression Denial of Service)."""
        if not isinstance(pattern, str):
            return False

        # Check for patterns that could cause exponential backtracking
        dangerous_patterns = [
            r'(\w+)*$',  # Nested quantifiers
            r'(\d+)+$',
            r'(a+)+',
            r'(.*)*',
            r'(.+)+',
        ]

        for dangerous in dangerous_patterns:
            try:
                if re.search(dangerous, pattern):
                    return True
            except:
                pass

        return False

    def sanitize_input(self, user_input: str) -> str:
        """
        Sanitize user input to prevent injection attacks.

        Args:
            user_input: Raw user input

        Returns:
            Sanitized input
        """
        # Remove potential command injection characters
        sanitized = user_input.replace("$", "")
        sanitized = sanitized.replace(";", "")
        sanitized = sanitized.replace("\\", "")

        # Limit length
        max_length = 1000
        if len(sanitized) > max_length:
            sanitized = sanitized[:max_length]

        return sanitized.strip()


def safe_parse_json(text: str) -> Optional[Any]:
    """
    Safely parse JSON from text, extracting JSON arrays or objects.

    Args:
        text: Text potentially containing JSON

    Returns:
        Parsed JSON or None if parsing fails
    """
    try:
        # First try direct parsing
        return json.loads(text)
    except:
        pass

    try:
        # Remove markdown code blocks if present
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            if end != -1:
                text = text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            if end != -1:
                text = text[start:end].strip()

        # Try to parse again after cleaning
        return json.loads(text)
    except:
        pass

    try:
        # Try to find JSON object
        start_obj = text.find("{")
        end_obj = text.rfind("}")

        if start_obj != -1 and end_obj != -1 and start_obj < end_obj:
            json_str = text[start_obj:end_obj + 1]
            return json.loads(json_str)

    except json.JSONDecodeError as e:
        logger.debug(f"JSON parsing failed: {e}")

    return None


# Global validator instance
pipeline_validator = PipelineValidator()