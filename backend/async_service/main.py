import asyncio
import os
import random
import ssl
import time
from typing import List, Optional

import httpx
from fastapi import FastAPI
from pydantic import BaseModel


class ModePayload(BaseModel):
    distance: int
    average_speed: int


class AsyncCalcRequest(BaseModel):
    estimate_id: int
    elevation_change: Optional[int] = 0
    modes: List[ModePayload]
    callback_url: str
    token: str


class AsyncCalcResponse(BaseModel):
    status: str
    estimate_id: int
    delay_seconds: int
    predicted_consumption: int


app = FastAPI(title="Async Battery Estimate Service")

def log(message: str) -> None:
    print(f"[async-service] {message}", flush=True)

def build_ssl_context() -> ssl.SSLContext | None:
    cert_path = os.environ.get("ASYNC_CERT_PATH")
    if not cert_path:
        return None
    try:
        context = ssl.create_default_context(cafile=cert_path)
        context.check_hostname = False
        return context
    except Exception:
        return None


def calculate_predicted_consumption(modes: List[ModePayload], elevation_change: int) -> int:
    base_consumption_per_km = 100
    total_consumption = 0.0

    for mode in modes:
        speed_coefficient = 0.4 + (mode.average_speed / 80)
        total_consumption += base_consumption_per_km * mode.distance * speed_coefficient

    if elevation_change:
        elevation_factor = 1 + (elevation_change / 1000)
        total_consumption *= elevation_factor

    return int(total_consumption)


@app.post("/async-calc", response_model=AsyncCalcResponse)
async def async_calc(payload: AsyncCalcRequest):
    started_at = time.time()
    log(f"calc request accepted: estimate_id={payload.estimate_id}, modes={len(payload.modes)}")
    delay_seconds = random.randint(5, 10)
    await asyncio.sleep(delay_seconds)

    predicted_consumption = calculate_predicted_consumption(
        payload.modes, payload.elevation_change or 0
    )
    log(
        "calc finished: estimate_id="
        f"{payload.estimate_id}, delay={delay_seconds}s, value={predicted_consumption}"
    )

    skip_verify = os.environ.get("ASYNC_SKIP_VERIFY", "1") == "1"
    ssl_context = None if skip_verify else build_ssl_context()
    async with httpx.AsyncClient(verify=ssl_context or False) as client:
        response = await client.put(
            payload.callback_url,
            json={
                "predicted_consumption": predicted_consumption,
                "token": payload.token,
            },
            timeout=10,
        )
    elapsed_ms = int((time.time() - started_at) * 1000)
    log(
        "callback sent: estimate_id="
        f"{payload.estimate_id}, status={response.status_code}, elapsed_ms={elapsed_ms}"
    )

    return AsyncCalcResponse(
        status="completed",
        estimate_id=payload.estimate_id,
        delay_seconds=delay_seconds,
        predicted_consumption=predicted_consumption,
    )
