import json
import tempfile
import os
from datetime import datetime, timezone, timedelta
import unittest
from pathlib import Path
from unittest.mock import patch
from zukunft_worker.cleanup import remove_demo_state
from zukunft_worker.runtime import TenantRuntime
from zukunft_worker.verifier import Verifier
from zukunft_worker.strategy import CustomerStrategy

USER='00000000-0000-4000-8000-000000000123'

class DemoTests(unittest.TestCase):
    def test_expired_demo_stops_before_starting_any_process(self):
        with tempfile.TemporaryDirectory() as root:
            strategy=CustomerStrategy(USER,Path(root),{}, {},demo=True,
                expires_at=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat())
            with patch.object(strategy,'shutdown') as shutdown, patch('zukunft_worker.strategy.subprocess.Popen') as spawn:
                state,error=strategy.reconcile({'desired_state':'running','capital_amount':100},[])
                self.assertEqual(state,'stopped');shutdown.assert_called_once();spawn.assert_not_called()

    def test_demo_cannot_switch_to_live_even_with_explicit_argument(self):
        from zukunft_worker.engine.trader.client import BinanceTrader
        with patch.dict(os.environ,{'CUSTOMER_MODE':'demo'}), patch('zukunft_worker.engine.trader.client.Client') as client, patch('zukunft_worker.engine.trader.client.settings.keys_for',return_value=('fake','fake','fake','fake')):
            trader=BinanceTrader(testnet=False)
            self.assertTrue(trader.testnet)
            self.assertTrue(client.call_args.kwargs['testnet'])
            self.assertEqual(trader.fut.FUTURES_TESTNET_URL,'https://demo-fapi.binance.com/fapi')

    @patch('zukunft_worker.runtime.BinanceFutures')
    def test_demo_cannot_load_live_account(self, client):
        with tempfile.TemporaryDirectory() as root:
            runtime=TenantRuntime({'user_id':USER,'customer_number':'Demo','account_type':'starter_demo'}, {'apiKey':'fake','apiSecret':'fake'},Path(root),False)
            self.assertTrue(runtime.demo)
            self.assertEqual(client.call_args.kwargs['base_url'],'https://demo-fapi.binance.com')

    def test_cleanup_is_scoped_and_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            folder=root/'customers'/USER
            folder.mkdir(parents=True)
            (folder/'engine.log').write_text('test')
            (root/f'{USER}.json').write_text('{}')
            (root/'live-customer.json').write_text('{}')
            remove_demo_state(root,USER)
            remove_demo_state(root,USER)
            self.assertFalse(folder.exists())
            self.assertFalse((root/f'{USER}.json').exists())
            self.assertTrue((root/'live-customer.json').exists())
            with self.assertRaises(ValueError):
                remove_demo_state(root,'../../')

    def test_verifier_uses_separate_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            demo=Verifier(Path(temp)/'verification-demo-cooldown.json')
            live=Verifier(Path(temp)/'verification-live-cooldown.json')
            self.assertEqual(demo.base_url,'https://demo-fapi.binance.com')
            self.assertEqual(live.base_url,'https://fapi.binance.com')

if __name__=='__main__':
    unittest.main()
