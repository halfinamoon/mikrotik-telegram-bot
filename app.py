"""
MikroTik Router Telegram Bot - Render.com Optimized
Webhook-based Flask bot for managing MikroTik RouterOS
"""

from flask import Flask, request, jsonify
import os
import logging
import hotspot
from routeros_api import RouterOsApiPool

# ============== Configuration ==============
app = Flask(__name__)

# Environment variables
BOT_TOKEN = os.getenv('BOT_TOKEN')
ROUTER_HOST = os.getenv('ROUTER_HOST')
ROUTER_PORT = int(os.getenv('ROUTER_PORT', '8728'))
ROUTER_USER = os.getenv('ROUTER_USER')
ROUTER_PASS = os.getenv('ROUTER_PASS')
ADMIN_IDS = {int(x) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip()}

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# RouterOS API Pool
try:
    pool = RouterOsApiPool(
        ROUTER_HOST,
        username=ROUTER_USER,
        password=ROUTER_PASS,
        port=ROUTER_PORT,
        use_ssl=False,
        plaintext_login=True
    )
    logger.info("RouterOS API initialized")
except Exception as e:
    logger.error(f"RouterOS API error: {e}")
    pool = None

hotspot.configure(pool, BOT_TOKEN, ADMIN_IDS)

# ============== Webhook ==============
@app.route(f'/{BOT_TOKEN}', methods=['POST'])
def webhook():
    """Main webhook handler"""
    if not hotspot.verify_secret(request.headers.get('X-Telegram-Bot-Api-Secret-Token')):
        logger.warning("Webhook secret rejected")
        return jsonify({'ok': False}), 403
    try:
        update = request.get_json(force=True)
    except Exception:
        return jsonify({'ok': False})
    hotspot.handle_update(update)
    return jsonify({'ok': True})

# ============== Health Check ==============
@app.route('/health', methods=['GET'])
def health():
    """Health check for Render"""
    return jsonify({'status': 'ok'})

# ============== Main ==============
if __name__ == '__main__':
    port = int(os.getenv('PORT', 10000))
    logger.info(f"🤖 Bot starting on port {port}")
    app.run(host='0.0.0.0', port=port, debug=False)
