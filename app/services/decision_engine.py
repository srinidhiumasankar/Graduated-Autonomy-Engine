from typing import Any, Dict
from app.services.risk_scoring_service import RiskScoringService
from app.services.policy_engine import PolicyEngine


class DecisionEngine:
    """Combines RiskScoringService and PolicyEngine to evaluate actions and make governance decisions."""

    def __init__(
        self,
        risk_scoring_service: RiskScoringService | None = None,
        policy_engine: PolicyEngine | None = None,
    ) -> None:
        """Initialize the Decision Engine with optional custom services.
        
        Args:
            risk_scoring_service: Instance of RiskScoringService.
            policy_engine: Instance of PolicyEngine.
        """
        self.risk_scoring_service = risk_scoring_service or RiskScoringService()
        self.policy_engine = policy_engine or PolicyEngine()

    def evaluate(self, action: Any) -> Dict[str, Any]:
        """Evaluate an action to produce a final governance decision.
        
        Args:
            action: The action object, dict, or Pydantic schema to evaluate.
            
        Returns:
            Dict containing:
                - risk_score (int: 0 to 100)
                - risk_level (str: 'Low', 'Medium', 'High')
                - recommendation (str: Mapping from PolicyEngine)
                - decision (str: 'AUTONOMOUS_EXECUTION', 'USER_CONFIRMATION', 'HUMAN_REVIEW')
                - reason (str: Detailed evaluation text explaining the result)
                - policy_used (str: Name of the active policy configuration file)
                - factor_breakdown (dict: Score breakdown for each factor)
        """
        # 1. Calculate Risk using RiskScoringService
        risk_result = self.risk_scoring_service.calculate_risk(action)
        risk_score = risk_result["overall_risk_score"]
        factor_breakdown = risk_result["factor_breakdown"]

        # 2. Get active thresholds, recommendations mapping, and feature flags from PolicyEngine
        thresholds = self.policy_engine.get_thresholds()
        recommendations = self.policy_engine.get_policy().get("recommendations", {})
        policy_name = self.policy_engine.policy_path.name

        low_threshold = thresholds.get("low", 30)
        medium_threshold = thresholds.get("medium", 70)

        # 3. Determine decision values and qualitative level based on Policy Engine
        # Respect thresholds: low (e.g. <= 30), medium (e.g. <= 70), high (e.g. > 70)
        if risk_score <= low_threshold:
            risk_level = "Low"
            recommendation = recommendations.get("low", "Autonomous Execution")
            decision = "AUTONOMOUS_EXECUTION"
        elif risk_score <= medium_threshold:
            risk_level = "Medium"
            recommendation = recommendations.get("medium", "User Confirmation Required")
            decision = "USER_CONFIRMATION"
        else:
            risk_level = "High"
            recommendation = recommendations.get("high", "Human Review Required")
            decision = "HUMAN_REVIEW"

        # 4. Respect feature flags from Policy Engine
        if not self.policy_engine.is_feature_enabled("policy_checks_enabled"):
            reason = (
                f"Governance checks are currently disabled by the active policy ({policy_name}). "
                f"Action bypasses standard constraints and defaults to AUTONOMOUS_EXECUTION. "
                f"Computed risk score was {risk_score} ({risk_level})."
            )
            decision = "AUTONOMOUS_EXECUTION"
        else:
            reason = (
                f"Action evaluated using policy '{policy_name}' with thresholds: low={low_threshold}, medium={medium_threshold}. "
                f"Computed risk score is {risk_score} (calculated from factors: "
                f"reversibility={factor_breakdown.get('reversibility')}, "
                f"data_scope={factor_breakdown.get('data_scope')}, "
                f"regulatory={factor_breakdown.get('regulatory')}, "
                f"confidence={factor_breakdown.get('confidence')}). "
                f"This matches a '{risk_level}' risk level leading to decision: {decision}."
            )

        return {
            "risk_score": risk_score,
            "risk_level": risk_level,
            "recommendation": recommendation,
            "decision": decision,
            "reason": reason,
            "policy_used": policy_name,
            "factor_breakdown": factor_breakdown,
        }
