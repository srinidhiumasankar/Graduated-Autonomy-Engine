import os
import yaml
from typing import Any, Dict
from pathlib import Path
from app.core.logging import get_logger

logger = get_logger(__name__)


class PolicyEngine:
    """Configurable Policy Engine that loads and validates governance rules from YAML.
    
    Falls back to safe defaults if the configuration file is missing, empty,
    or structurally invalid.
    """

    # Safe fallback default policy configuration
    DEFAULT_POLICY: Dict[str, Any] = {
        "thresholds": {
            "low": 30,
            "medium": 70
        },
        "weights": {
            "reversibility": 0.35,
            "data_scope": 0.25,
            "regulatory": 0.20,
            "confidence": 0.20
        },
        "recommendations": {
            "low": "Autonomous Execution",
            "medium": "User Confirmation Required",
            "high": "Human Review Required"
        },
        "features": {
            "policy_checks_enabled": True,
            "override_allowed": False
        }
    }

    def __init__(self, policy_path: str | Path | None = None) -> None:
        """Initialize the Policy Engine with a specific config file path.
        
        Args:
            policy_path: Path to the policy YAML file. Defaults to 'app/policies/default_policy.yaml'.
        """
        if policy_path is None:
            # Resolve relative to the project root directory
            project_root = Path(__file__).resolve().parents[2]
            self.policy_path = project_root / "app" / "policies" / "default_policy.yaml"
        else:
            self.policy_path = Path(policy_path)
            
        self._policy: Dict[str, Any] = self.DEFAULT_POLICY.copy()
        self.load_policy()

    def load_policy(self) -> None:
        """Load governance policy configuration from the YAML file.
        
        Validates the configuration and falls back to safe defaults if the YAML file
        is missing, empty, or structurally invalid.
        """
        if not self.policy_path.exists():
            logger.warning(
                "Policy config file not found at %s. Falling back to default policy.",
                self.policy_path
            )
            self._policy = self.DEFAULT_POLICY.copy()
            return

        try:
            with open(self.policy_path, "r", encoding="utf-8") as f:
                content = yaml.safe_load(f)

            if content is None:
                logger.warning(
                    "Policy config file at %s is empty. Falling back to default policy.",
                    self.policy_path
                )
                self._policy = self.DEFAULT_POLICY.copy()
                return

            if self._validate_policy(content):
                self._policy = content
                logger.info("Governance policy successfully loaded from %s.", self.policy_path)
            else:
                logger.warning(
                    "Policy config at %s failed validation. Falling back to default policy.",
                    self.policy_path
                )
                self._policy = self.DEFAULT_POLICY.copy()

        except Exception as e:
            logger.error(
                "Error loading policy config from %s: %s. Falling back to default policy.",
                self.policy_path,
                e,
                exc_info=True
            )
            self._policy = self.DEFAULT_POLICY.copy()

    def reload_policy(self) -> None:
        """Reload the governance policy from the configuration file."""
        self.load_policy()

    def get_policy(self) -> Dict[str, Any]:
        """Return the current active policy configuration."""
        return self._policy

    def get_thresholds(self) -> Dict[str, int | float]:
        """Return the active risk thresholds configuration."""
        return self._policy.get("thresholds", self.DEFAULT_POLICY["thresholds"])

    def get_weights(self) -> Dict[str, float]:
        """Return the active factor weights configuration."""
        return self._policy.get("weights", self.DEFAULT_POLICY["weights"])

    def is_feature_enabled(self, feature_name: str) -> bool:
        """Check if a specific policy check feature flag is enabled.
        
        Args:
            feature_name: Name of the feature flag.
            
        Returns:
            bool: True if enabled, False otherwise (or if the feature is undefined).
        """
        features = self._policy.get("features", {})
        return bool(features.get(feature_name, False))

    def _validate_policy(self, config: Any) -> bool:
        """Validate the structure and values of a loaded policy configuration dictionary.
        
        Returns:
            bool: True if configuration is valid, False otherwise.
        """
        if not isinstance(config, dict):
            logger.debug("Validation failed: Configuration is not a dictionary.")
            return False

        # 1. Validate Thresholds
        thresholds = config.get("thresholds")
        if not isinstance(thresholds, dict):
            logger.debug("Validation failed: 'thresholds' block is missing or not a dictionary.")
            return False
        
        low = thresholds.get("low")
        medium = thresholds.get("medium")
        if not (isinstance(low, (int, float)) and isinstance(medium, (int, float))):
            logger.debug("Validation failed: Threshold levels must be numbers.")
            return False
        if not (0 <= low < medium <= 100):
            logger.debug(
                "Validation failed: Threshold bounds must satisfy 0 <= low < medium <= 100. Got: low=%s, medium=%s",
                low, medium
            )
            return False

        # 2. Validate Weights
        weights = config.get("weights")
        if not isinstance(weights, dict):
            logger.debug("Validation failed: 'weights' block is missing or not a dictionary.")
            return False
        
        required_weight_keys = {"reversibility", "data_scope", "regulatory", "confidence"}
        if not required_weight_keys.issubset(weights.keys()):
            logger.debug(
                "Validation failed: 'weights' is missing one or more required keys: %s",
                required_weight_keys
            )
            return False
            
        weight_values = []
        for key in required_weight_keys:
            val = weights.get(key)
            if not isinstance(val, (int, float)) or val < 0:
                logger.debug("Validation failed: Weight for '%s' must be a non-negative number.", key)
                return False
            weight_values.append(val)

        total_weight = sum(weight_values)
        # Check if weights sum to approximately 1.0 (within margin of error)
        if abs(total_weight - 1.0) > 1e-4:
            logger.debug("Validation failed: Weights must sum to 1.0 (sum is %s).", total_weight)
            return False

        # 3. Validate Recommendations
        recommendations = config.get("recommendations")
        if not isinstance(recommendations, dict):
            logger.debug("Validation failed: 'recommendations' block is missing or not a dictionary.")
            return False
            
        required_rec_keys = {"low", "medium", "high"}
        if not required_rec_keys.issubset(recommendations.keys()):
            logger.debug("Validation failed: 'recommendations' must contain keys: %s", required_rec_keys)
            return False
            
        for key in required_rec_keys:
            if not isinstance(recommendations.get(key), str):
                logger.debug("Validation failed: Recommendation for '%s' must be a string.", key)
                return False

        # 4. Validate Features
        features = config.get("features")
        if not isinstance(features, dict):
            logger.debug("Validation failed: 'features' block is missing or not a dictionary.")
            return False
            
        for key, val in features.items():
            if not isinstance(val, bool):
                logger.debug("Validation failed: Feature flag '%s' must be a boolean.", key)
                return False

        return True
