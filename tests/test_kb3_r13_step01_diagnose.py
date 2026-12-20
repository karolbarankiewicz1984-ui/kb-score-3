import io
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch, Mock

from scripts import kb3_r13_step01_diagnose as d

AT = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)

class DiagnosticTests(unittest.TestCase):
    def test_loop_counter_no_command_leak(self):
        with patch.object(d.subprocess, "run", return_value=Mock(stdout=
                "COMMAND\nbash /home/u/kb3_r13_shadow_cycle_userland.sh loop\n"
                "bash /home/u/kb3_r13_shadow_cycle_userland.sh once\n")):
            self.assertEqual(d.loop_count(), 1)

    def test_read_only_pending_and_mature(self):
        for mature in (False, True):
            with self.subTest(mature=mature), tempfile.TemporaryDirectory() as root:
                private=Path(root); state=private/"r13-shadow-v1"
                (state/"source-cache").mkdir(parents=True)
                (state/"settled").mkdir()
                (state/"lock").touch()
                inputs=private/"r13-protocol.test";inputs.mkdir()
                (inputs/"r13-protocol-inputs.json").touch()
                (private/"A89_P0_CONFIG.json").write_text("{}")
                for i in range(15): (state/"source-cache"/f"{i}.json").touch()
                t=AT-timedelta(hours=4) if mature else AT
                rows={str(i):{"snapshot":{"fixture":{"scope":"ESP","match_id":str(i%12),
                    "kickoff_utc":t.isoformat()}}} for i in range(26)}
                bridge=types.SimpleNamespace(ProofStore=lambda _:None,
                    cached_source=lambda p,i:(b"",{"host_created_at_utc":t.isoformat()}))
                def reconcile(st,*args):
                    args[-1](st/"settled/1.json", {})
                    return {"SETTLED":1,"MISSING_RESULT_IN_CACHE":25}, {}, {"x"}, 1
                output=io.StringIO()
                from unittest.mock import patch
                with patch.dict("sys.modules", {"scripts.kb3_p2_native_host_bridge":bridge}), \
                     patch.object(d,"loop_count",return_value=1), \
                     patch.object(d.cycle.shadow,"now",return_value=AT), \
                     patch.object(d.cycle.shadow,"load_input",return_value={}), \
                     patch.object(d.cycle,"verified_protocol",return_value=({},None)), \
                     patch.object(d.cycle,"audit_frozen",return_value=rows), \
                     patch.object(d.cycle,"load_observations",return_value=(None,{}, {},t)), \
                     patch.object(d.cycle,"reconcile",side_effect=reconcile), redirect_stdout(output):
                    d.inspect(private)
                self.assertIn("R13_STEP01_DIAGNOSTIC_READY", output.getvalue())
                self.assertIn("ELIGIBLE_NOT_YET_PERSISTED" if mature else "NOT_MATURE", output.getvalue())
                self.assertFalse(list((state/"settled").glob("*.json")))

if __name__=="__main__": unittest.main()
