"""TradeLocker Studio is not an import target for this project.

Public pages say Studio runs inside the TradeLocker desktop app, uses the
broker login, and edits Backtrader-style Python there. The Studio Creator API
documented at https://api.tradelocker.com/studio is a seller marketplace, and
its server is not the demo trading host. None of those sources say that logging
into GatesFX loads this repository. No Studio adapter is implemented.
"""

STUDIO_RUNTIME_VERIFIED = False
STUDIO_BLOCKER = (
    "Studio execution of this project is not verified. Public docs place Studio "
    "inside the desktop app and describe a seller API at api.tradelocker.com/studio. "
    "They do not document an import or login hook that starts this code. "
    "Logging into GatesFX does not start this bot. The supported entry point in "
    "this build is the external command `ashtar`, and it does not transmit orders."
)
EXTERNAL_ENTRYPOINT = "python -m ashtar_bot.cli"


def studio_status() -> dict[str, object]:
    return {
        "studio_runtime_verified": STUDIO_RUNTIME_VERIFIED,
        "blocker": STUDIO_BLOCKER,
        "external_entrypoint": EXTERNAL_ENTRYPOINT,
        "login_starts_bot": False,
        "adapter_implemented": False,
    }
