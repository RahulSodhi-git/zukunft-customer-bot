from __future__ import annotations

import logging
import time

from .config import Settings
from .control_plane import ControlPlane
from .crypto import CredentialDecryptor
from .runtime import TenantRuntime
from .strategy import atomic_json
from .cleanup import remove_demo_state
from datetime import datetime

LOGGER = logging.getLogger("zukunft-worker")


class WorkerAgent:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.control = ControlPlane(settings.api_base_url, settings.worker_token)
        self.decryptor = CredentialDecryptor(settings.private_key_path)
        self.runtimes: dict[str, TenantRuntime] = {}

    def reconcile_once(self) -> int:
        accounts = self.control.accounts()
        active_ids: set[str] = set()
        snapshots = []
        for account in accounts:
            user_id = str(account["user_id"])
            active_ids.add(user_id)
            try:
                runtime = self.runtimes.get(user_id)
                version = int(account.get("credential_version", 0))
                if runtime and runtime.strategy and runtime.strategy.process:
                    if runtime.credential_version != version:
                        paused_account = {**account, "desired_state": "paused"}
                        runtime.update(paused_account)
                        snapshot = runtime.snapshot()
                        if snapshot["openPositions"]:
                            snapshot["error"] = "Waiting for positions to close before loading replacement credentials; exits remain active."
                            snapshots.append(snapshot)
                            continue
                        runtime.strategy.shutdown()
                if runtime is None or runtime.credential_version != version:
                    credentials = self.decryptor.decrypt(str(account["binance_ciphertext"]))
                    coinalyze = self.decryptor.decrypt(str(account["coinalyze_ciphertext"]))
                    # Provision every workspace automatically, but allocate scarce
                    # engine processes only when Start is requested and capacity exists.
                    admitted = False
                    runtime = TenantRuntime(account, credentials, self.settings.state_dir,
                                            admitted, coinalyze)
                    self.runtimes[user_id] = runtime
                    LOGGER.info("Provisioned customer %s", account.get("customer_number"))
                else:
                    runtime.update(account)
                process = runtime.strategy.process if runtime.strategy else None
                alive = process is not None and process.poll() is None
                used = sum(1 for key,item in self.runtimes.items() if key != user_id
                           and item.strategy and item.strategy.process
                           and item.strategy.process.poll() is None)
                waiting = (account.get('desired_state')=='running' and not alive
                           and used >= getattr(self.settings,'max_engines',1))
                if (self.settings.execution_enabled and not runtime.strategy and not waiting
                        and account.get('desired_state')=='running'
                        and float(account.get('capital_amount') or 0)>=100):
                    runtime = TenantRuntime(account,
                        self.decryptor.decrypt(str(account['binance_ciphertext'])),
                        self.settings.state_dir,True,
                        self.decryptor.decrypt(str(account['coinalyze_ciphertext'])))
                    self.runtimes[user_id]=runtime
                if waiting and runtime.strategy:
                    runtime.update({**account,'desired_state':'paused'})
                snapshot = runtime.snapshot()
                if waiting:
                    snapshot['actualState']='paused'
                    snapshot['error']='Your workspace is ready; Start is queued until worker capacity is available.'
                runtime.last_snapshot = snapshot
                snapshots.append(snapshot)
            except Exception as exc:  # one customer must never stop the others
                LOGGER.error("Customer %s sync failed (%s)", account.get("customer_number", user_id), type(exc).__name__)
                runtime = self.runtimes.get(user_id)
                if runtime and runtime.strategy:
                    atomic_json(runtime.strategy.directory / "entry_control.json", {"entries_paused": True})
                previous = getattr(self.runtimes.get(user_id), "last_snapshot", {})
                snapshots.append({
                    "userId": user_id,
                    "actualState": "error",
                    "error": "Exchange sync failed. Displayed positions may be stale; trading health is not confirmed.",
                    "openPositions": previous.get("openPositions", []),
                    "recentClosedTrades": previous.get("recentClosedTrades", []),
                    "credentialVersion": version,
                })
        for user_id in set(self.runtimes) - active_ids:
            runtime = self.runtimes[user_id]
            if getattr(runtime, 'demo', False):
                if runtime.strategy:
                    runtime.strategy.shutdown()
                remove_demo_state(self.settings.state_dir,user_id)
                self.runtimes.pop(user_id,None)
                continue
            if runtime.strategy and runtime.strategy.process:
                # Subscription/connection loss must not abandon open-position exits.
                runtime.update({**runtime.account, "desired_state": "paused"})
                try:
                    runtime.snapshot()
                except Exception:
                    LOGGER.error("Removed customer exit monitoring needs operator review")
            else:
                self.runtimes.pop(user_id, None)
        self.control.heartbeat(self.settings.worker_id, snapshots)
        # A durable tombstone lets cleanup resume after a worker/server restart.
        cleanup = self.control._request('GET','/worker/cleanup?workerId='+self.settings.worker_id)
        if isinstance(cleanup,dict):
            done=[]
            for user_id in cleanup.get('users',[]):
                runtime=self.runtimes.get(user_id)
                if runtime and not runtime.demo:
                    raise RuntimeError('Refusing to delete live customer state')
                if runtime and runtime.strategy:
                    runtime.strategy.shutdown()
                remove_demo_state(self.settings.state_dir,user_id)
                self.runtimes.pop(user_id,None)
                done.append(user_id)
            if done:
                self.control._request('POST','/worker/cleanup',{'users':done,'workerId':self.settings.worker_id})
        return len(snapshots)

    def run_forever(self) -> None:
        LOGGER.info("Worker %s started; execution_enabled=%s", self.settings.worker_id,
                    self.settings.execution_enabled)
        while True:
            started = time.monotonic()
            try:
                count = self.reconcile_once()
                LOGGER.info("Reconciled %d customer account(s)", count)
            except Exception:
                LOGGER.exception("Worker reconciliation failed")
            elapsed = time.monotonic() - started
            time.sleep(max(1, self.settings.poll_seconds - elapsed))

