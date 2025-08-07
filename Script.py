#!/usr/bin/python3


import sys
import json
import requests
import logging
import os
from collections import defaultdict
from datetime import datetime

LOG_DIR = "/var/log/zabbix_scripts"
LOG_FILE = os.path.join(LOG_DIR, "monitor_api_individual.log")
os.makedirs(LOG_DIR, exist_ok=True)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
file_handler = logging.FileHandler(LOG_FILE)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(file_handler)
console_handler = logging.StreamHandler(sys.stderr)
console_handler.setLevel(logging.WARNING)
console_handler.setFormatter(logging.Formatter('%(levelname)s - %(message)s'))
logger.addHandler(console_handler)

def fetch_all_transactions(base_url: str, api_token: str, date_to_fetch: str = None) -> list:
    all_transactions = []
    headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}
    target_date_str = date_to_fetch or datetime.now().strftime("%Y-%m-%d")
    params = {"date": target_date_str, "init_time": "00:00:00", "finish_time": "23:59:59", "page_size": 500, "page": 0}
    endpoint = f"{base_url}/api/payments"

    logger.info(f"Buscando dados para a data {target_date_str}...")

    while True:
        try:
            response = requests.get(endpoint, headers=headers, params=params, timeout=45)
            response.raise_for_status()
            data = response.json()
            page_transactions = data.get("content", [])
            if not page_transactions:
                break
            all_transactions.extend(page_transactions)
            if params["page"] >= data.get("total_pages", 1) - 1: break
            params["page"] += 1
        except requests.exceptions.RequestException as err:
            logger.error(f"Erro na requisição: {err}")
            break

    logger.info(f"Busca finalizada. Total de {len(all_transactions)} transações encontradas.")
    return all_transactions


def processar_por_status(transactions: list, total_geral: int) -> list:
    status_map = {1: "Confirmada", 2: "Desfeita", 3: "Negada"}
    contadores = defaultdict(int)
    for item in transactions:
        status_num = item.get("status", 1)
        contadores[status_map.get(status_num, "Indefinido")] += 1
    resultado = [{"status": v, "total": t, "percentual": round((t / total_geral) * 100, 2) if total_geral > 0 else 0} for v, t in contadores.items()]
    return sorted(resultado, key=lambda x: x["total"], reverse=True)

def processar_por_bandeira(transactions: list, total_geral: int) -> list:
    contadores = defaultdict(int)
    for item in transactions:
        contadores[item.get("brand", "Desconhecida")] += 1
    resultado = [{"bandeira": v, "total": t, "percentual": round((t / total_geral) * 100, 2) if total_geral > 0 else 0} for v, t in contadores.items()]
    return sorted(resultado, key=lambda x: x["total"], reverse=True)

def processar_por_merchant(transactions: list, total_geral: int) -> list:
    contadores = defaultdict(int)
    for item in transactions:
        contadores[item.get("merchant", "Desconhecido")] += 1
    resultado = [{"merchant": v, "total": t, "percentual": round((t / total_geral) * 100, 2) if total_geral > 0 else 0} for v, t in contadores.items()]
    return sorted(resultado, key=lambda x: x["total"], reverse=True)

def processar_por_adquirente(transactions: list, total_geral: int) -> list:
    ADQUIRENTES_MAP = {
        2: "EntrePay",
        3: "Adiq",
        10: "Rede",
        17: "Getnet"
    }
    contadores = defaultdict(int)
    for item in transactions:
        acquirer_id = item.get("acquirer")
        acquirer_name = ADQUIRENTES_MAP.get(acquirer_id, f"Desconhecida (ID: {acquirer_id})")
        contadores[acquirer_name] += 1
    resultado = [{"adquirente": valor, "total": total, "percentual": round((total / total_geral) * 100, 2) if total_geral > 0 else 0} for valor, total in contadores.items()]
    return sorted(resultado, key=lambda x: x["total"], reverse=True)

def processar_por_modelo_terminal(transactions: list, total_geral: int) -> list:
    contadores = defaultdict(int)
    for item in transactions:
        contadores[item.get("terminal_model", "N/A")] += 1
    resultado = [{"modelo_terminal": v, "total": t, "percentual": round((t / total_geral) * 100, 2) if total_geral > 0 else 0} for v, t in contadores.items()]
    return sorted(resultado, key=lambda x: x["total"], reverse=True)

def processar_por_produto(transactions: list, total_geral: int) -> list:
    contadores = defaultdict(int)
    for item in transactions:
        contadores[item.get("product_type", "N/A")] += 1
    resultado = [{"produto": v, "total": t, "percentual": round((t / total_geral) * 100, 2) if total_geral > 0 else 0} for v, t in contadores.items()]
    return sorted(resultado, key=lambda x: x["total"], reverse=True)

def main():
    if len(sys.argv) < 3 or len(sys.argv) > 4:
        logger.error("Uso: ./script.py <api_base_url> <api_token> [data_especifica YYYY-MM-DD]")
        sys.exit(1)

    api_base_url, api_token = sys.argv[1], sys.argv[2]
    specific_date = sys.argv[3] if len(sys.argv) == 4 else None

    transactions = fetch_all_transactions(api_base_url, api_token, specific_date)

    if transactions is None:
        print(json.dumps({"error": "Falha ao buscar dados da API.", "geral": {"total_transacoes": 0}}))
        return

    total_transacoes = len(transactions)

    resumo_status = processar_por_status(transactions, total_transacoes)
    resumo_bandeira = processar_por_bandeira(transactions, total_transacoes)
    resumo_merchant = processar_por_merchant(transactions, total_transacoes)
    resumo_adquirente = processar_por_adquirente(transactions, total_transacoes)
    resumo_terminal = processar_por_modelo_terminal(transactions, total_transacoes)
    resumo_produto = processar_por_produto(transactions, total_transacoes)

    final_json = {
        "geral": {"total_transacoes": total_transacoes},
        "por_status": resumo_status,
        "por_bandeira": resumo_bandeira,
        "por_merchant": resumo_merchant,
        "por_adquirente": resumo_adquirente,
        "por_modelo_terminal": resumo_terminal,
        "por_produto": resumo_produto
    }

    final_json["zabbix_discovery"] = {
        "status": [{"{#STATUS}": item["status"]} for item in resumo_status],
        "bandeira": [{"{#BANDEIRA}": item["bandeira"]} for item in resumo_bandeira],
        "merchant": [{"{#MERCHANT}": item["merchant"]} for item in resumo_merchant],
        "adquirente": [{"{#ADQUIRENTE}": item["adquirente"]} for item in resumo_adquirente],
        "modelo_terminal": [{"{#MODELO_TERMINAL}": item["modelo_terminal"]} for item in resumo_terminal],
        "produto": [{"{#PRODUTO}": item["produto"]} for item in resumo_produto]
    }

    print(json.dumps(final_json, indent=4, ensure_ascii=False))

if __name__ == "__main__":
    main()
