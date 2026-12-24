import tempfile
import threading
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

import httpx
from fastapi import FastAPI

from app.main import app, serve_frontend
from app.services import database


class HistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_upgrade_preserves_history_and_avoids_sort(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            database, "DATABASE_PATH", str(Path(tmp) / "history.db")
        ):
            await database.init_db()
            await database.execute_insert("INSERT INTO conversations VALUES ('a','title','model',1,1)")
            await database.execute_insert(
                "INSERT INTO messages (id,conversation_id,role,content,created_at) "
                "VALUES ('1','a','user','hello',1)"
            )
            await database.execute_update("DROP INDEX idx_messages_history")
            await database.init_db()
            query = "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at"
            rows = await database.execute_query(query, ("a",))
            self.assertEqual([row["content"] for row in rows], ["hello"])
            plan = await database.execute_query("EXPLAIN QUERY PLAN " + query, ("a",))
            self.assertTrue(any("SEARCH" in row["detail"] for row in plan))
            self.assertFalse(any("TEMP B-TREE" in row["detail"] for row in plan))
            await database.execute_update("DELETE FROM conversations WHERE id = 'a'")
            self.assertEqual(await database.execute_query(query, ("a",)), [])


class EndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_attachment_reference_survives_reload_and_failed_inference(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(database, "DATABASE_PATH", str(Path(tmp) / "state.db")),
            patch("app.api.chat.ollama_service.get_model_capabilities", return_value=set()),
            patch("app.api.chat.memory_service.build_chat_memory_payload", return_value={}),
            patch("app.api.chat.ollama_service.supports_thinking", side_effect=RuntimeError("offline")),
        ):
            await database.init_db()
            attachment = {"id": "card", "storage_id": "file", "name": "笔记.txt", "kind": "text"}
            payload = {
                "conversation_id": "chat",
                "model": "test",
                "messages": [{"role": "user", "content": "summarize"}],
                "attachments": [{**attachment, "text": "full file content"}],
            }
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/api/chat/completions", json=payload)
                self.assertIn("offline", response.text)
                payload["attachments"] = []
                await client.post("/api/chat/completions", json=payload)
                history = (await client.get("/api/chat/conversations/chat")).json()["messages"]
                self.assertEqual([msg["attachments"] for msg in history], [[attachment], []])

    async def test_upload_round_trip_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            database, "DATABASE_PATH", str(Path(tmp) / "state.db")
        ), patch("app.api.uploads.resolve_runtime_state_dir", return_value=Path(tmp)):
            await database.init_db()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                data = b"abc" * 800000
                files = {"file": ("sample.bin", data)}
                result = await client.post("/api/uploads", files=files)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["size"], len(data))
                self.assertEqual((await client.get(result.json()["url"])).content, data)
                with patch("app.api.uploads.execute_insert", side_effect=RuntimeError):
                    self.assertEqual((await client.post("/api/uploads", files=files)).status_code, 500)
                self.assertEqual(len(list((Path(tmp) / "uploads").iterdir())), 1)

    async def test_hardware_probe_runs_off_event_loop_and_reads_first_gpu(self):
        loop_thread = threading.get_ident()
        threads = []

        def probe(*args, **kwargs):
            threads.append(threading.get_ident())
            return CompletedProcess([], 0, "GPU A, 8192, 1024\nGPU B, 4096, 512\n")

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with patch("platform.system", return_value="Linux"), patch("subprocess.run", probe):
                response = await client.get("/api/system/hardware")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(threads)
        self.assertNotIn(loop_thread, threads)
        self.assertEqual(response.json()["gpu_vram_used"], 1024 * 1024**2)

    async def test_web_routes_and_missing_assets(self):
        web = FastAPI()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("web")
            (root / "main.js").write_text("script")
            serve_frontend(web, root)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web), base_url="http://test") as client:
                for route in ("/", "/chat", "/models?tab=transfers", "/memory", "/computer-use"):
                    self.assertEqual((await client.get(route)).text, "web")
                self.assertEqual((await client.get("/main.js")).text, "script")
                for route in ("/api/missing", "/missing.js"):
                    self.assertEqual((await client.get(route)).status_code, 404)
