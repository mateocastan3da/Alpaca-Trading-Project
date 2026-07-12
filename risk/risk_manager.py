from __future__ import annotations

from dataclasses import dataclass

from config import settings
from utils.logger import setup_logger


logger = setup_logger("risk_manager")


SECTOR_MAP: dict[str, str] = {
    "AVGO": "Technology",
    "MU": "Technology",
    "PLTR": "Technology",
    "ORCL": "Technology",
    "LMT": "Defense",
    "NOC": "Defense",
    "RTX": "Defense",
    "GD": "Defense",
    "XOM": "Energy",
    "WMT": "Consumer Defensive",
}


@dataclass(frozen=True)
class RiskCheckResult:
    """
    Stores the result of a portfolio-level risk check.
    """

    approved: bool
    reason: str
    symbol: str
    sector: str
    projected_position_value: float
    projected_sector_exposure: float


def check_new_position(
    symbol: str,
    account_equity: float,
    proposed_position_value: float,
    open_positions: dict[str, float],
) -> RiskCheckResult:
    """
    Check whether a proposed position satisfies portfolio risk limits.

    Parameters
    ----------
    symbol:
        Proposed stock ticker.

    account_equity:
        Current total account equity.

    proposed_position_value:
        Dollar value of the new position.

    open_positions:
        Existing positions stored as:

        {
            "AVGO": 9000.0,
            "LMT": 8000.0,
        }
    """

    symbol = symbol.upper()

    if account_equity <= 0:
        raise ValueError(
            "Account equity must be greater than zero."
        )

    if proposed_position_value <= 0:
        raise ValueError(
            "Proposed position value must be greater than zero."
        )

    sector = SECTOR_MAP.get(
        symbol,
        "Unknown",
    )

    if symbol in open_positions:
        return RiskCheckResult(
            approved=False,
            reason=f"A position in {symbol} is already open.",
            symbol=symbol,
            sector=sector,
            projected_position_value=proposed_position_value,
            projected_sector_exposure=0.0,
        )

    if len(open_positions) >= settings.max_open_positions:
        return RiskCheckResult(
            approved=False,
            reason=(
                "Maximum number of open positions "
                f"({settings.max_open_positions}) reached."
            ),
            symbol=symbol,
            sector=sector,
            projected_position_value=proposed_position_value,
            projected_sector_exposure=0.0,
        )

    proposed_position_pct = (
        proposed_position_value / account_equity
    )

    if proposed_position_pct > settings.max_position_pct:
        return RiskCheckResult(
            approved=False,
            reason=(
                "Proposed position exceeds the maximum "
                f"position cap of {settings.max_position_pct:.1%}."
            ),
            symbol=symbol,
            sector=sector,
            projected_position_value=proposed_position_value,
            projected_sector_exposure=0.0,
        )

    same_sector_symbols = [
        open_symbol
        for open_symbol in open_positions
        if SECTOR_MAP.get(
            open_symbol,
            "Unknown",
        ) == sector
    ]

    if len(same_sector_symbols) >= settings.max_positions_per_sector:
        return RiskCheckResult(
            approved=False,
            reason=(
                f"Maximum number of positions in the "
                f"{sector} sector reached."
            ),
            symbol=symbol,
            sector=sector,
            projected_position_value=proposed_position_value,
            projected_sector_exposure=0.0,
        )

    current_sector_value = sum(
        position_value
        for open_symbol, position_value in open_positions.items()
        if SECTOR_MAP.get(
            open_symbol,
            "Unknown",
        ) == sector
    )

    projected_sector_value = (
        current_sector_value
        + proposed_position_value
    )

    projected_sector_exposure = (
        projected_sector_value / account_equity
    )

    if (
        projected_sector_exposure
        > settings.max_sector_exposure
    ):
        return RiskCheckResult(
            approved=False,
            reason=(
                f"Projected {sector} exposure would exceed "
                f"{settings.max_sector_exposure:.1%}."
            ),
            symbol=symbol,
            sector=sector,
            projected_position_value=proposed_position_value,
            projected_sector_exposure=projected_sector_exposure,
        )

    logger.info(
        (
            "Risk check approved for %s | "
            "Sector: %s | "
            "Position value: $%.2f | "
            "Projected sector exposure: %.2f%%"
        ),
        symbol,
        sector,
        proposed_position_value,
        projected_sector_exposure * 100,
    )

    return RiskCheckResult(
        approved=True,
        reason="Position satisfies portfolio risk limits.",
        symbol=symbol,
        sector=sector,
        projected_position_value=proposed_position_value,
        projected_sector_exposure=projected_sector_exposure,
    )