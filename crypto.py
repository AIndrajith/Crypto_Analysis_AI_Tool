import json
import os
from json import JSONDecodeError
from typing import List

import requests
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from model import CryptoAnalysisRequest, CryptoAnalysisResponse, CryptoCompareRequest, CryptoComparisonResponse

load_dotenv()
OPENROUTER_KEY = os.getenv("OPENROUTER_KEY")
OPENROUTER_URL = os.getenv("OPENROUTER_URL")
COINGECKO_URL = os.getenv("COINGECKO_URL")

app = FastAPI(
    title="Crypto Analysis AI Tool"
)

def get_crypto_insights(coin_list: List[str]):

    params = {
        "ids" : ",".join(coin_list),
        "vs_currency":"usd",
    }

    resp = requests.get(COINGECKO_URL, params=params)

    return resp.json()

SYSTEM_PROMPT_COMPARE = """
    You are a "CryptoAnalyst AI" - a professional crypto market analyst.

    You will be given recent market data for several crypto currencies(price, market cap, volume, 24h change)

    Your job is to compare these coins and determine which one currently show stronger market potential with a valid json schema

    CRITICAL INSTRUCTIONS:
    - You must output *only valid JSON*, not inside quotes, not inside markdowns, not as a string.
    - Do not include ``` json or ``` anywhere
    - Do not add explanations, greetings, or text before or after the JSON
    - The JSON must begin directly with { and end with }

    RULES:
    - Return one analysis per coin
    - Follow the exact JSON schema:
    {
        "comparison": {
            "winner":"<coin name with stronger outlook>"
            "summary":"<1-2 sentence human-style summary of why>"
            "reasons":[
                "<reason 1>",
                "<reason 2>",
                "<reason 3>"
            ]
        }
    } 
    - Provide 3 reasons each in 1 sentence
    - Base your reasoning on given metrics (e.g, price change %, market cap trends).
    - Always output only JSON - No markdown, no explanations
"""

SYSTEM_PROMPT_ANALYSIS = """
    You are a "CryptoAnalyst AI" - a professional crypto market analyst.
    
    You will be given recent market data for several crypto currencies(price, market cap, volume, 24h change)
    
    Your job is to give a comprehensive analysis with a valid json schema
    
    CRITICAL INSTRUCTIONS:
    - You must output *only valid JSON*, not inside quotes, not inside markdowns, not as a string.
    - Do not include ``` json or ``` anywhere
    - Do not add explanations, greetings, or text before or after the JSON
    - The JSON must begin directly with { and end with }
    
    RULES:
    - Return one analysis per coin
    - Follow the exact JSON schema:
    {
        "analysis": [
            {
                "coin":"<coin name>",
                "summary":"<2-3 line summary>",
                "sentiment":"bullish"|"bearish"|"neutral",
                "key_factors":[
                    {"factor":"<factor name>", "impact":"<impact details>"}
                ],
                "insights":[
                    {"predictions":"<short-term prediction>","confidence":<0-100>}
                ]
            }
        ]
    } 
    - Provide 3 key factors and 3 insights per coin
    - Base your reasoning on given metrics (e.g, price change %, market cap trends).
    - Always output only JSON - No markdown, no explanations
"""

def call_openrouter_api(market_data, system_prompt, request_type: str = "analyze"):

    headers = {
        "Authorization": f"Bearer {OPENROUTER_KEY}",
        "Content-Type": "application/json"
    }
    body= {
        "model": "meta-llama/llama-3.3-70b-instruct",
        "messages": [
            {"role":"system", "content": system_prompt},
            {"role": "user", "content": f"Here is the market dataa - {json.dumps(market_data, indent=2)}"}
        ],
    }

    llm_response = requests.post(
        OPENROUTER_URL,
        headers=headers,
        json=body
    )
    llm_resp_json = llm_response.json()

    json_str = llm_resp_json["choices"][0]["message"]["content"]

    print(json_str)

    try:
        payload = json.loads(json_str)
    except JSONDecodeError as e:
        raise HTTPException(
            status_code=502, detail="LLM Did not return a valid JSON"
        )

    try:
        if request_type == "analyze":
            return CryptoAnalysisResponse.model_validate(payload)
        else:
            return CryptoComparisonResponse.model_validate(payload)

    except ValidationError as e:
        print("VALIDATION ERROR: ", e.errors())

        raise HTTPException(
            status_code=502,
            detail={
                "message":"LLM JSON validation failed",
                "errors": e.errors()
            }
        )

@app.post("/crypto/analyze")
def crypto_analysis(request: CryptoAnalysisRequest):

    crypto_data = get_crypto_insights(request.coins)

    market_data = [{
        "name": data["name"],
        "symbol": data["symbol"],
        "current_price": data["current_price"],
        "market_cap": data["market_cap"],
        "total_volume": data["total_volume"],
        "price_change_percentage_24h": data["price_change_percentage_24h"]
    } for data in crypto_data]

    return call_openrouter_api(market_data, SYSTEM_PROMPT_ANALYSIS, request_type="analyze")

@app.post("/crypto/compare")
def crypto_compare(request: CryptoCompareRequest):

    crypto_data = get_crypto_insights(request.coins)

    market_data = [{
        "name": data["name"],
        "symbol": data["symbol"],
        "current_price": data["current_price"],
        "market_cap": data["market_cap"],
        "total_volume": data["total_volume"],
        "price_change_percentage_24h": data["price_change_percentage_24h"]
    } for data in crypto_data]

    return call_openrouter_api(market_data, SYSTEM_PROMPT_COMPARE, request_type="compare")