"""Load and validate the bridge config (TOML)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class IndexerConfig:
    name: str
    base_url: str


@dataclass(frozen=True)
class TokenRoute:
    """One KRC-20 -> KCC-20 route, e.g. DOGK."""

    tick: str                 # KRC-20 ticker, e.g. "DOGK"
    burn_address: str         # KRC-20 transfers to this address are burns
    kcc20_covenant_id: str    # official KCC-20 token identity
    decimals: int             # must match on both sides for a 1:1 swap
    mint_allowance: int       # max total ever minted, in smallest units
    opens_at: int             # unix seconds; burns before this are ignored
    closes_at: int            # unix seconds; burns after this are ignored
    deposit_sompi: int = 0    # KAS (sompi) the holder must send first; 0 = no deposit needed


@dataclass(frozen=True)
class Config:
    network: str                       # "mainnet" or "testnet-10"
    db_path: Path
    poll_seconds: int
    confirm_seconds: int               # wait this long after a burn before minting
    indexers: tuple[IndexerConfig, ...]
    routes: tuple[TokenRoute, ...]
    mint_command: tuple[str, ...]      # external minter, see minter.py
    alert_webhook: str | None = None
    deposit_address: str | None = None   # where holders send the deposit (the issuer address)
    kaspa_api: str | None = None         # Kaspa REST API base: each burn is checked on chain
                                         # through it, and deposits are read from it
    extra: dict = field(default_factory=dict)


class ConfigError(ValueError):
    pass


def load(path: str | Path) -> Config:
    raw = tomllib.loads(Path(path).read_text())
    try:
        bridge = raw["bridge"]
        indexers = tuple(
            IndexerConfig(name=i["name"], base_url=i["base_url"].rstrip("/"))
            for i in raw["indexer"]
        )
        routes = tuple(
            TokenRoute(
                tick=r["tick"].upper(),
                burn_address=r["burn_address"],
                kcc20_covenant_id=r["kcc20_covenant_id"],
                decimals=int(r["decimals"]),
                mint_allowance=int(r["mint_allowance"]),
                opens_at=int(r["opens_at"]),
                closes_at=int(r["closes_at"]),
                deposit_sompi=int(r.get("deposit_sompi", 0)),
            )
            for r in raw["route"]
        )
        cfg = Config(
            network=bridge["network"],
            db_path=Path(bridge["db_path"]),
            poll_seconds=int(bridge.get("poll_seconds", 20)),
            confirm_seconds=int(bridge.get("confirm_seconds", 120)),
            indexers=indexers,
            routes=routes,
            mint_command=tuple(bridge["mint_command"]),
            alert_webhook=bridge.get("alert_webhook") or None,
            deposit_address=bridge.get("deposit_address") or None,
            kaspa_api=(bridge.get("kaspa_api") or "").rstrip("/") or None,
        )
    except KeyError as e:
        raise ConfigError(f"missing config key: {e}") from e
    validate(cfg)
    return cfg


def validate(cfg: Config) -> None:
    if cfg.network not in ("mainnet", "testnet-10"):
        raise ConfigError("network must be 'mainnet' or 'testnet-10'")
    if len(cfg.indexers) < 1:
        raise ConfigError("at least one KRC-20 indexer is required")
    if not (cfg.kaspa_api or "").startswith("https://"):
        raise ConfigError("kaspa_api (https://...) is required: every burn is checked on chain through it")
    if not cfg.routes:
        raise ConfigError("no token routes configured")
    ticks = [r.tick for r in cfg.routes]
    if len(set(ticks)) != len(ticks):
        raise ConfigError("duplicate tick in routes")
    for r in cfg.routes:
        if r.mint_allowance <= 0:
            raise ConfigError(f"{r.tick}: mint_allowance must be positive")
        if r.closes_at <= r.opens_at:
            raise ConfigError(f"{r.tick}: closes_at must be after opens_at")
        prefix = "kaspa:" if cfg.network == "mainnet" else "kaspatest:"
        if not r.burn_address.startswith(prefix):
            raise ConfigError(f"{r.tick}: burn_address must start with {prefix}")
    if any(r.deposit_sompi < 0 for r in cfg.routes):
        raise ConfigError("deposit_sompi cannot be negative")
    if any(r.deposit_sompi > 0 for r in cfg.routes):
        prefix = "kaspa:" if cfg.network == "mainnet" else "kaspatest:"
        if not (cfg.deposit_address or "").startswith(prefix):
            raise ConfigError(f"deposits are on: deposit_address must start with {prefix}")
    if not cfg.mint_command:
        raise ConfigError("mint_command is empty")
