"""
Analysis History Service.

Provides JSON-based storage for analysis history,
search, and retrieval functionality.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class AnalysisRecord:
    request_id: str
    timestamp: float
    contract_type: str
    analysis_type: str
    risk_score: int
    risk_level: str
    recommendation: str
    summary: str
    data: Dict[str, Any]
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "timestamp": self.timestamp,
            "datetime": datetime.fromtimestamp(self.timestamp).isoformat(),
            "contract_type": self.contract_type,
            "analysis_type": self.analysis_type,
            "risk_score": self.risk_score,
            "risk_level": self.risk_level,
            "recommendation": self.recommendation,
            "summary": self.summary,
            "data": self.data,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AnalysisRecord":
        return cls(
            request_id=data["request_id"],
            timestamp=data["timestamp"],
            contract_type=data["contract_type"],
            analysis_type=data["analysis_type"],
            risk_score=data["risk_score"],
            risk_level=data["risk_level"],
            recommendation=data["recommendation"],
            summary=data["summary"],
            data=data.get("data", {}),
            metadata=data.get("metadata", {}),
        )


class HistoryStore:
    def __init__(self, storage_path: Optional[str] = None) -> None:
        if storage_path is None:
            storage_path = os.getenv(
                "HISTORY_STORAGE_PATH",
                "storage/analysis_history.json",
            )

        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

        self.records: List[AnalysisRecord] = []
        self._load()

        self.max_records = int(os.getenv("HISTORY_MAX_RECORDS", "1000"))
        self.retention_days = int(os.getenv("HISTORY_RETENTION_DAYS", "30"))

    def _load(self) -> None:
        if not self.storage_path.exists():
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.records = [
                    AnalysisRecord.from_dict(r) for r in data.get("records", [])
                ]
            logger.info(
                "History loaded",
                extra={"records": len(self.records)},
            )
        except Exception as e:
            logger.error(
                "Failed to load history",
                extra={"error": str(e)},
            )
            self.records = []

    def _save(self) -> None:
        data = {
            "last_updated": datetime.now().isoformat(),
            "records": [r.to_dict() for r in self.records],
        }

        try:
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(
                "Failed to save history",
                extra={"error": str(e)},
            )

    def add_record(
        self,
        request_id: str,
        contract_type: str,
        analysis_type: str,
        result: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        record = AnalysisRecord(
            request_id=request_id,
            timestamp=time.time(),
            contract_type=contract_type,
            analysis_type=analysis_type,
            risk_score=result.get("risk_score", 0),
            risk_level=result.get("risk_level", "unknown"),
            recommendation=result.get("recommendation", "review"),
            summary=result.get("summary", "")[:200],
            data=result,
            metadata=metadata or {},
        )

        self.records.insert(0, record)

        if len(self.records) > self.max_records:
            self.records = self.records[: self.max_records]

        self._save()
        logger.info(
            "Record added",
            extra={"request_id": request_id},
        )

    def get_record(self, request_id: str) -> Optional[AnalysisRecord]:
        for record in self.records:
            if record.request_id == request_id:
                return record
        return None

    def get_recent(
        self,
        limit: int = 10,
        contract_type: Optional[str] = None,
    ) -> List[AnalysisRecord]:
        records = self.records

        if contract_type:
            records = [
                r for r in records
                if r.contract_type == contract_type
            ]

        return records[:limit]

    def search(
        self,
        query: str,
        field: str = "summary",
        limit: int = 10,
    ) -> List[AnalysisRecord]:
        query = query.lower()
        results = []

        for record in self.records:
            value = getattr(record, field, "")
            if value and query in value.lower():
                results.append(record)

        return results[:limit]

    def get_by_date_range(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> List[AnalysisRecord]:
        start_ts = start_date.timestamp()
        end_ts = end_date.timestamp()

        return [
            r for r in self.records
            if start_ts <= r.timestamp <= end_ts
        ]

    def get_by_risk_level(
        self,
        risk_level: str,
    ) -> List[AnalysisRecord]:
        return [
            r for r in self.records
            if r.risk_level == risk_level
        ]

    def get_by_recommendation(
        self,
        recommendation: str,
    ) -> List[AnalysisRecord]:
        return [
            r for r in self.records
            if r.recommendation == recommendation
        ]

    def get_statistics(self) -> Dict[str, Any]:
        if not self.records:
            return {
                "total_analyses": 0,
                "by_risk_level": {},
                "by_contract_type": {},
                "by_recommendation": {},
                "average_risk_score": 0,
            }

        by_risk = {}
        by_type = {}
        by_rec = {}
        total_score = 0

        for record in self.records:
            by_risk[record.risk_level] = by_risk.get(record.risk_level, 0) + 1
            by_type[record.contract_type] = by_type.get(
                record.contract_type, 0
            ) + 1
            by_rec[record.recommendation] = by_rec.get(record.recommendation, 0) + 1
            total_score += record.risk_score

        return {
            "total_analyses": len(self.records),
            "by_risk_level": by_risk,
            "by_contract_type": by_type,
            "by_recommendation": by_rec,
            "average_risk_score": round(
                total_score / len(self.records), 2
            ),
            "first_analysis": (
                datetime.fromtimestamp(self.records[-1].timestamp).isoformat()
                if self.records else None
            ),
            "last_analysis": (
                datetime.fromtimestamp(self.records[0].timestamp).isoformat()
                if self.records else None
            ),
        }

    def delete_old_records(self, days: int = 30) -> int:
        cutoff = time.time() - (days * 86400)
        old_records = [
            r for r in self.records if r.timestamp < cutoff
        ]

        self.records = [r for r in self.records if r.timestamp >= cutoff]

        deleted = len(old_records)
        if deleted > 0:
            self._save()
            logger.info(
                "Old records deleted",
                extra={"count": deleted, "days": days},
            )

        return deleted

    def clear(self) -> int:
        count = len(self.records)
        self.records = []
        self._save()
        logger.info("History cleared", extra={"count": count})
        return count

    def export_csv(self) -> str:
        lines = [
            "request_id,timestamp,contract_type,analysis_type,risk_score,risk_level,recommendation,summary"
        ]

        for record in self.records:
            dt = datetime.fromtimestamp(record.timestamp).isoformat()
            summary = record.summary.replace(",", ";").replace("\n", " ")
            lines.append(
                f"{record.request_id},{dt},{record.contract_type},"
                f"{record.analysis_type},{record.risk_score},"
                f"{record.risk_level},{record.recommendation},"
                f'"{summary}"'
            )

        return "\n".join(lines)


history_store = HistoryStore()


def add_to_history(
    request_id: str,
    contract_type: str,
    analysis_type: str,
    result: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    history_store.add_record(
        request_id,
        contract_type,
        analysis_type,
        result,
        metadata,
    )


def get_history(
    limit: int = 10,
    contract_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    records = history_store.get_recent(limit, contract_type)
    return [r.to_dict() for r in records]


def search_history(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    records = history_store.search(query, limit=limit)
    return [r.to_dict() for r in records]


def get_history_stats() -> Dict[str, Any]:
    return history_store.get_statistics()


def clear_history() -> int:
    return history_store.clear()


def delete_old_records(days: int = 30) -> int:
    return history_store.delete_old_records(days)