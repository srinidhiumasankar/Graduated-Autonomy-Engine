from typing import Any


class RiskScoringService:
    """Service for calculating action risk scores and determining autonomy recommendations.
    
    This service evaluates action risks based on four core factors:
    - Reversibility: How easily the action can be undone.
    - Data Scope: The volume/scale of impact of the action.
    - Regulatory Category: The regulatory compliance overhead of the domain.
    - Confidence: The certainty/reliability level of the model/agent.
    """

    # Default weights for each factor. Must sum to 1.0.
    # Higher weights mean the factor contributes more to the overall risk score.
    DEFAULT_WEIGHTS = {
        "reversibility": 0.35,
        "data_scope": 0.25,
        "regulatory": 0.20,
        "confidence": 0.20,
    }

    def __init__(self, weights: dict[str, float] | None = None) -> None:
        """Initialize the risk scoring service.

        Args:
            weights: Optional custom dictionary of weights for the risk factors.
                     Expected keys: 'reversibility', 'data_scope', 'regulatory', 'confidence'.
        """
        self.weights = self.DEFAULT_WEIGHTS.copy()
        if weights:
            # Update default weights with any custom overrides
            for factor, weight in weights.items():
                if factor in self.weights:
                    self.weights[factor] = weight
            
            # Normalize weights to ensure they sum to 1.0
            total_weight = sum(self.weights.values())
            if total_weight > 0:
                self.weights = {k: v / total_weight for k, v in self.weights.items()}

    def calculate_risk(self, action: Any) -> dict[str, Any]:
        """Evaluate an action and produce a risk score, risk level, breakdown, and recommendation.

        Args:
            action: The action object, Pydantic schema, or dictionary to assess.

        Returns:
            A dictionary containing:
                - overall_risk_score (int: 0 to 100)
                - risk_level (str: 'Low', 'Medium', 'High')
                - factor_breakdown (dict: individual factor scores)
                - recommendation (str: 'Autonomous Execution', 'User Confirmation Required', 'Human Review Required')
        """
        # Extract necessary fields safely from action input
        action_type = self._get_action_attribute(action, "action_type", "")
        description = self._get_action_attribute(action, "description", "")
        domain = self._get_action_attribute(action, "domain", "")
        records_affected = self._get_action_attribute(action, "records_affected", 1)
        confidence = self._get_action_attribute(action, "confidence", None)

        # Calculate individual factor scores (0 to 100)
        reversibility_score = self.calculate_reversibility_score(action_type, description)
        data_scope_score = self.calculate_data_scope_score(records_affected)
        regulation_score = self.calculate_regulatory_score(domain)
        confidence_score = self.calculate_confidence_score(confidence)

        # Calculate overall weighted risk score
        weighted_score = (
            (reversibility_score * self.weights["reversibility"]) +
            (data_scope_score * self.weights["data_scope"]) +
            (regulation_score * self.weights["regulatory"]) +
            (confidence_score * self.weights["confidence"])
        )
        
        # Ensure overall risk score is strictly an integer within [0, 100]
        overall_risk_score = max(0, min(100, round(weighted_score)))

        # Determine risk level and recommendation
        risk_level = self._get_risk_level(overall_risk_score)
        recommendation = self._get_recommendation(overall_risk_score)

        return {
            "overall_risk_score": overall_risk_score,
            "risk_level": risk_level,
            "factor_breakdown": {
                "reversibility_score": reversibility_score,
                "data_scope_score": data_scope_score,
                "regulation_score": regulation_score,
                "confidence_score": confidence_score,
                # Include simple keys for convenience
                "reversibility": reversibility_score,
                "data_scope": data_scope_score,
                "regulatory": regulation_score,
                "confidence": confidence_score,
            },
            "recommendation": recommendation,
        }

    def calculate_reversibility_score(self, action_type: str, description: str) -> int:
        """Calculate the reversibility risk score (0 to 100).
        
        A lower score means the action is highly/easily reversible (lower risk).
        A higher score means the action is irreversible or hard to reverse (higher risk).
        """
        action_type_clean = action_type.strip().lower()
        desc_clean = description.strip().lower()

        # Keywords indicating low risk (easily reversible operations)
        low_risk_keywords = [
            "read", "get", "query", "select", "fetch", "view", "list", 
            "check", "verify", "show", "search", "inspect", "audit"
        ]
        
        # Keywords indicating high risk (irreversible operations or external actions)
        high_risk_keywords = [
            "delete", "destroy", "remove", "terminate", "transfer", "send", 
            "publish", "commit", "cancel", "execute", "purge", "drop", 
            "wipe", "refund", "charge", "deploy", "revoke", "disable"
        ]

        # 1. Match high-risk operations
        if any(kw in action_type_clean for kw in high_risk_keywords) or any(kw in desc_clean for kw in high_risk_keywords):
            return 90
        
        # 2. Match low-risk read-only operations
        if any(kw in action_type_clean for kw in low_risk_keywords) or any(kw in desc_clean for kw in low_risk_keywords):
            return 20

        # 3. Default to medium risk (creations, edits, updates)
        return 50

    def calculate_data_scope_score(self, records_affected: int) -> int:
        """Calculate data scope risk score (0 to 100) based on records affected.
        
        A larger volume of affected records increases the blast radius and overall risk.
        """
        if records_affected <= 0:
            return 0
        elif records_affected == 1:
            return 10
        elif records_affected <= 10:
            return 30
        elif records_affected <= 100:
            return 60
        elif records_affected <= 1000:
            return 85
        else:
            return 100

    def calculate_regulatory_score(self, domain: str) -> int:
        """Calculate the regulatory category risk score (0 to 100) based on the domain.
        
        Evaluates the domain's legal and compliance sensitivity.
        """
        domain_clean = domain.strip().lower()

        # Highly regulated domains (e.g. Finance, Healthcare, Privacy/PII)
        high_risk_domains = [
            "healthcare", "finance", "medical", "banking", "pharma", 
            "legal", "compliance", "privacy", "security", "pii"
        ]
        
        # Moderately regulated domains (e.g. Sales, Marketing, HR)
        medium_risk_domains = [
            "billing", "inventory", "sales", "crm", "marketing", 
            "analytics", "logistics", "operations", "hr", "human_resources"
        ]
        
        # Low risk / internal domains
        low_risk_domains = [
            "support", "education", "testing", "development", 
            "public", "general", "demo", "sandbox"
        ]

        if any(d in domain_clean for d in high_risk_domains):
            return 90
        elif any(d in domain_clean for d in medium_risk_domains):
            return 50
        elif any(d in domain_clean for d in low_risk_domains):
            return 15
        
        # Default fallback for unknown domains
        return 40

    def calculate_confidence_score(self, confidence: float | None) -> int:
        """Calculate confidence risk score (0 to 100).
        
        Risk score increases as agent confidence decreases.
        Supports both [0.0, 1.0] float and [0.0, 100.0] percentage inputs.
        """
        if confidence is None:
            # Default to a medium-high confidence (75%)
            confidence = 0.75
            
        # Convert 0-100 percentage values to 0.0-1.0 range
        if confidence > 1.0:
            confidence = confidence / 100.0

        # Bound confidence between 0.0 and 1.0
        confidence = max(0.0, min(1.0, confidence))
        
        # Calculate risk score (inverse of confidence)
        return round((1.0 - confidence) * 100)

    def _get_action_attribute(self, action: Any, attr: str, default: Any = None) -> Any:
        """Extract an attribute from the action safely regardless of its type."""
        if isinstance(action, dict):
            return action.get(attr, default)
        
        # Try Pydantic V2/V1 model dump methods
        if hasattr(action, "model_dump"):
            try:
                return action.model_dump().get(attr, default)
            except Exception:
                pass
        if hasattr(action, "dict"):
            try:
                return action.dict().get(attr, default)
            except Exception:
                pass
                
        # Try standard object attribute
        return getattr(action, attr, default)

    def _get_risk_level(self, score: int) -> str:
        """Map score to a qualitative risk level."""
        if score <= 30:
            return "Low"
        elif score <= 70:
            return "Medium"
        else:
            return "High"

    def _get_recommendation(self, score: int) -> str:
        """Map score to a clear governance recommendation action."""
        if score <= 30:
            return "Autonomous Execution"
        elif score <= 70:
            return "User Confirmation Required"
        else:
            return "Human Review Required"
