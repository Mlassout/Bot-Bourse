# ⚡ Route Bot — Algorithmic Trading Bot

Bot de trading algorithmique complet en Python qui analyse les marchés en temps réel, prend des décisions d'achat/vente automatiques et notifie via Discord.

```
┌─────────────────────────────────────────────────────────────────┐
│                        Route Bot Architecture                   │
│                                                                 │
│   ┌──────────┐    ┌──────────────┐    ┌──────────────────────┐  │
│   │ Yahoo    │───▶│  strategy.py │───▶│    decision.py       │  │
│   │ Finance  │    │  (TA signals)│    │  (BUY/SELL/HOLD)     │  │
│   └──────────┘    └──────────────┘    └──────────┬───────────┘  │
│                                                  │               │
│   ┌──────────┐    ┌──────────────┐               │               │
│   │ Twitter/ │───▶│ sentiment.py │───────────────┘               │
│   │ ntscraper│    │ VADER+FinBERT│                               │
│   └──────────┘    └──────────────┘                               │
│                                                  │               │
│                              ┌───────────────────▼────────────┐  │
│                              │         portfolio.py           │  │
│                              │  buy / sell / stop-loss / TP   │  │
│                              └───────────────────┬────────────┘  │
│                                                  │               │
│   ┌──────────────────┐       ┌───────────────────▼────────────┐  │
│   │ Discord Webhook  │◀──────│         notifier.py            │  │
│   └──────────────────┘       └────────────────────────────────┘  │
│                                                                   │
│   ┌──────────────────────────────────────────────────────────┐   │
│   │  FastAPI Dashboard  (localhost:8000)                     │   │
│   │  WebSocket push • Chart.js • Dark theme                  │   │
│   └──────────────────────────────────────────────────────────┘   │
└───────────────────────────────────────────────────────────────────┘
```

## Prérequis

- **Python 3.11+**
- **~1 Go RAM** disponible (pour FinBERT)
- ~420 Mo d'espace disque (téléchargement FinBERT automatique au premier lancement)
- Connexion Internet

## Installation

```bash
# 1. Cloner / décompresser le projet
cd trading-bot

# 2. Créer un environnement virtuel
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# .venv\Scripts\activate   # Windows

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Configurer l'environnement
cp .env.example .env
# Éditer .env avec vos valeurs
```

## Configuration `.env`

```env
# URL du webhook Discord (obligatoire pour les notifications)
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...

# Budget virtuel initial en dollars
BUDGET_INITIAL=5000

# Montant investi par trade
RISK_PER_TRADE=1000

# Intervalle de vérification en minutes
CHECK_INTERVAL_MINUTES=5

# Symboles à analyser (séparés par des virgules)
SYMBOLS=AAPL,MSFT,NVDA,TSLA,AMZN,META,GOOGL,AMD,NFLX,PLTR
```

## Lancement

```bash
# Lancer le bot complet (dashboard + boucle de trading)
python main.py

# Dashboard disponible sur : http://localhost:8000

# Test rapide du prix actuel
python -c "from bot.market import get_current_price; print(get_current_price('AAPL'))"

# Test du signal technique
python -c "from bot.strategy import generate_signal; import json; print(json.dumps(generate_signal('AAPL'), indent=2))"

# Lancer les tests unitaires
python -m pytest test_bot.py -v
```

## Fonctionnalités

| Fonctionnalité | Détail |
|---|---|
| Données de marché | Yahoo Finance (yfinance) — gratuit |
| Analyse technique | SMA20/50, RSI14, MACD 12/26/9, Bollinger Bands |
| Sentiment | VADER (local, 0 clé) + FinBERT (Hugging Face, 0 clé) |
| Décision | Combinaison signal technique + score sentiment |
| Gestion du risque | Stop-loss −5%, take-profit +8% automatiques |
| Notifications | Discord Webhooks (ordres BUY/SELL + résumé quotidien 17h ET) |
| Dashboard | FastAPI + WebSocket + Chart.js, thème dark |
| Persistance | Fichiers JSON locaux (`data/`) |

## Structure du projet

```
trading-bot/
├── main.py              # Orchestration principale
├── config.py            # Variables d'environnement + logging
├── requirements.txt
├── .env.example
├── test_bot.py          # Tests unitaires (pytest)
├── bot/
│   ├── market.py        # Yahoo Finance
│   ├── strategy.py      # Indicateurs techniques + signal
│   ├── sentiment.py     # VADER + FinBERT
│   ├── decision.py      # Moteur de décision
│   ├── portfolio.py     # Portefeuille virtuel JSON
│   └── notifier.py      # Discord webhooks
├── dashboard/
│   ├── server.py        # FastAPI + WebSocket
│   └── static/
│       ├── index.html
│       ├── style.css
│       └── app.js
└── data/
    ├── portfolio.json   # État du portefeuille (auto-créé)
    └── trades.json      # Historique des trades (auto-créé)
```

## Logique de décision

```
Signal BUY  ← SMA20 > SMA50  ET  RSI < 70  ET  prix ≈ BB basse  ET  MACD > Signal
Signal SELL ← SMA20 < SMA50  ET  RSI > 70  ET  prix ≈ BB haute  ET  MACD < Signal

Filtre sentiment :
  • BUY  annulé  si sentiment < 0.50  (marché stressé)
  • SELL retardé si sentiment > 0.60  (marché encore confiant)

Gestion des risques :
  • Stop-loss  : vente automatique si PnL ≤ −5%
  • Take-profit: vente automatique si PnL ≥ +8%
```

## ⚠️ Avertissement légal

> **Ce bot est un outil d'apprentissage et de simulation.** Il opère sur un portefeuille **entièrement virtuel** et n'exécute **aucun ordre réel** sur un broker. Les signaux générés ne constituent pas des conseils en investissement. Les performances passées ne préjugent pas des performances futures. L'auteur décline toute responsabilité quant à d'éventuelles pertes financières résultant d'une utilisation de ce logiciel sur des marchés réels.
