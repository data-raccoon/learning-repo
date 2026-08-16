from dataclasses import dataclass
from typing import Any
@dataclass
class Datum: value: Any=None; source: Any=None; confidence: str="unavailable"; note: str=None
def validate_financials(x):
 assert isinstance(x,dict) and isinstance(x.get("annual"),list); return True
