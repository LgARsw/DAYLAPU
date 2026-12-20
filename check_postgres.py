"""Локальная проверка SQL и маршрутов через настоящий PostgreSQL. Записи откатываются."""
from contextlib import contextmanager
from unittest.mock import patch
import uuid
from fastapi.testclient import TestClient
from app import db, main


def verify():
    with db.connect() as conn, conn.transaction(force_rollback=True):
        if conn.info.dbname != "pawworld":
            raise RuntimeError("Ожидалась база pawworld.")
        @contextmanager
        def same_connection():
            yield conn

        # Один клиент и одна транзакция. Временные строки не видны другим подключениям.
        with patch.object(main, "connect", same_connection), patch.object(main, "init_db", lambda: None):
            with TestClient(main.app) as c:
                assert c.get("/api/health").json()["database"] == "postgresql"
                shelters = c.get("/api/shelters").json()
                assert shelters, "Нужен хотя бы один приют"
                before = c.get("/api/report").json()
                name = "Проба-" + uuid.uuid4().hex[:8]
                response = c.post("/api/pets",data={"name":name,"age":"2 года","species":"dog","goal":"25",
                    "shelter_id":str(shelters[0]["id"]),"description":"Проверка транзакции без публикации."})
                assert response.status_code == 201, response.text
                pet_id = response.json()["id"]
                detail = f"/api/pets/{pet_id}"
                assert c.get("/api/pets",params={"q":name}).json()[0]["id"] == pet_id
                assert c.post(detail+"/interest").json()["interests"] == 1
                too_much = c.post("/api/donations", json={"pet_id":pet_id,"amount":26,"comment":"Лимит"})
                assert too_much.status_code == 409, too_much.text
                result = c.post("/api/donations", json={"pet_id":pet_id,"amount":25,"comment":"Проверка"})
                assert result.status_code == 201, result.text
                assert c.get(detail).json()["raised"] == 25
                closed = c.post("/api/donations", json={"pet_id":pet_id,"amount":1,"comment":"Закрыто"})
                assert closed.status_code == 409, closed.text
                after = c.get("/api/report").json()
                assert after["collected"] == before["collected"]+25
                assert after["balance"] == before["balance"]+25
                assert after["spent"] == before["spent"]
    with db.connect() as conn:
        assert conn.execute("SELECT 1 FROM pets WHERE id=%s AND name=%s",(pet_id,name)).fetchone() is None
    print("PostgreSQL OK. Test rows rolled back.")


if __name__ == "__main__":
    verify()
