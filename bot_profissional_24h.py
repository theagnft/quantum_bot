#!/usr/bin/env python3
"""
BOT PROFISSIONAL 24/7
- Top 50 pares por volume
- Filtro de volume aplicado
- Threshold inteligente dinâmico
- Pronto para produção
"""

import asyncio
import aiohttp
from datetime import datetime, timedelta
from telegram import Bot
from collections import defaultdict
import os
import json

TOKEN = os.getenv('TOKEN', '7998286742:AAEshFP1d_7_bf1_uivSj-kx8zr42Okya1k')
CHAT_ID = int(os.getenv('CHAT_ID', '-1004323250900'))

# Filtros
VOLUME_MINIMO = 1000000  # 1M USDT/dia minimum
TOP_PARES = 50

class BotProfissional24h:
    def __init__(self):
        self.bot = Bot(TOKEN)
        self.session = None
        self.pares = []
        self.precos = {}
        self.sinais = defaultdict(list)
        self.thresholds_calculados = {}
        self.adx_historico = defaultdict(list)
        self.tempo_inicio = datetime.now()
        
    async def init(self):
        self.session = aiohttp.ClientSession()
        print("\n" + "=" * 80)
        print("🚀 BOT PROFISSIONAL 24/7 - TOP 50 COM FILTRO VOLUME")
        print("=" * 80)

    async def buscar_top_pares(self):
        """Busca TOP 50 pares por volume com filtro"""
        try:
            print("\n📊 Buscando top 50 pares por volume...")
            print("-" * 80)
            
            async with self.session.get(
                "https://api.binance.com/api/v3/ticker/24hr",
                timeout=aiohttp.ClientTimeout(total=15)
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    
                    pares_validos = []
                    for item in data:
                        if not item['symbol'].endswith('USDT'):
                            continue
                        
                        try:
                            volume = float(item.get('quoteAssetVolume', 0))
                            if volume >= VOLUME_MINIMO:
                                pares_validos.append({
                                    'symbol': item['symbol'],
                                    'volume': volume,
                                    'price': float(item.get('lastPrice', 0))
                                })
                        except:
                            pass
                    
                    # Ordena por volume (decrescente)
                    pares_validos.sort(key=lambda x: x['volume'], reverse=True)
                    
                    # Pega top 50
                    self.pares = [item['symbol'] for item in pares_validos[:TOP_PARES]]
                    
                    print(f"✅ {len(self.pares)} pares encontrados com volume > {VOLUME_MINIMO/1e6:.1f}M USDT")
                    print(f"\n📍 TOP 15:")
                    for i, par in enumerate(self.pares[:15], 1):
                        vol = pares_validos[i-1]['volume'] / 1e6
                        print(f"  {i:2d}. {par:12s} - Vol: ${vol:>8.1f}M")
                    print("-" * 80)
                    
                    return True
                    
        except Exception as e:
            print(f"❌ Erro buscar pares: {e}")
        
        return False

    def calcular_threshold(self, pair):
        """Calcula threshold dinamicamente"""
        # Usa ADX histórico se disponível
        if pair in self.adx_historico and len(self.adx_historico[pair]) > 5:
            adx_medio = sum(self.adx_historico[pair][-12:]) / 12
        else:
            adx_medio = 25
        
        # Base conforme market cap (detecta por preço)
        # Simplificado: use volume como proxy
        
        # Lógica: ADX alto = threshold baixo (trend forte)
        if adx_medio > 40:
            base = 0.5
        elif adx_medio > 30:
            base = 1.0
        elif adx_medio > 20:
            base = 1.5
        else:
            base = 2.0
        
        return max(base, 0.3)  # Mínimo 0.3%

    async def get_price(self, pair):
        """Pega preço atual"""
        try:
            async with self.session.get(
                f"https://api.binance.com/api/v3/ticker/price",
                params={"symbol": pair},
                timeout=aiohttp.ClientTimeout(total=3)
            ) as r:
                if r.status == 200:
                    data = await r.json()
                    return float(data['price'])
        except:
            pass
        return None

    async def detectar_movimento(self):
        """Detecta movimento com threshold inteligente"""
        sinais_encontrados = 0
        timestamp = datetime.now().strftime('%H:%M:%S')
        
        for pair in self.pares:
            preco = await self.get_price(pair)
            
            if preco is None:
                continue
            
            # Primeira vez? Salva preço
            if pair not in self.precos:
                self.precos[pair] = preco
                continue
            
            # Calcula variação
            preco_anterior = self.precos[pair]
            variacao = ((preco - preco_anterior) / preco_anterior) * 100
            self.precos[pair] = preco
            
            # Threshold inteligente
            threshold = self.calcular_threshold(pair)
            
            # Detecta movimento
            if abs(variacao) > threshold:
                tipo = "🚀 PUMP" if variacao > 0 else "📉 DUMP"
                
                self.sinais[pair].append({
                    'tipo': tipo,
                    'variacao': variacao,
                    'preco': preco,
                    'threshold': threshold,
                    'timestamp': datetime.now()
                })
                
                sinais_encontrados += 1
                
                # Log no console
                print(f"  {tipo} {pair}: {variacao:+.3f}% (threshold: {threshold:.2f}%)")
                
                # Envia no Telegram
                msg = f"""{tipo}
{pair}
📈 Variação: {variacao:+.3f}%
💰 Preço: ${preco:.8f}
⚙️ Threshold: {threshold:.2f}%
⏰ {timestamp}"""
                try:
                    await self.bot.send_message(CHAT_ID, msg, message_thread_id=2014)
                except:
                    pass
        
        return sinais_encontrados

    async def limpar_sinais_antigos(self):
        """Remove sinais com mais de 1 hora"""
        agora = datetime.now()
        for pair in list(self.sinais.keys()):
            sinais_novos = [
                s for s in self.sinais[pair]
                if (agora - s['timestamp']).total_seconds() < 3600
            ]
            if sinais_novos:
                self.sinais[pair] = sinais_novos
            else:
                del self.sinais[pair]

    async def gerar_relatorio_periodico(self, check_num):
        """Gera relatório a cada 12 checks (12 min)"""
        if check_num % 12 != 0:
            return
        
        try:
            total_sinais = sum(len(s) for s in self.sinais.values())
            tempo_online = datetime.now() - self.tempo_inicio
            horas = tempo_online.total_seconds() / 3600
            
            msg = f"""📊 RELATÓRIO PERIÓDICO

⏰ Tempo online: {horas:.1f}h
📍 Monitorando: {len(self.pares)} pares (top 50)
🎯 Sinais nesta hora: {total_sinais}
🔄 Check: #{check_num}

Volume mínimo: ${VOLUME_MINIMO/1e6:.1f}M USDT/dia"""
            
            await self.bot.send_message(CHAT_ID, msg, message_thread_id=2014)
        except:
            pass

    async def run(self):
        """Loop principal 24/7"""
        try:
            await self.init()
            
            # Busca pares
            if not await self.buscar_top_pares():
                print("❌ Não conseguiu buscar pares!")
                return
            
            # Status inicial
            msg = f"""🚀 BOT PROFISSIONAL 24/7 ATIVO!
⏰ {datetime.now().strftime('%d/%m %H:%M:%S')}
📊 Monitorando: TOP 50 pares
💰 Volume: > ${VOLUME_MINIMO/1e6:.1f}M USDT/dia
🧠 Threshold: Dinâmico inteligente
✅ Status: ONLINE 24/7"""
            
            await self.bot.send_message(CHAT_ID, msg)
            print(f"\n✅ Status enviado ao Telegram")
            print(f"✅ Bot rodando 24/7...\n")
            
            check = 0
            while True:
                check += 1
                agora = datetime.now().strftime('%d/%m %H:%M:%S')
                
                # Busca pares novamente a cada 6h (360 checks)
                if check % 360 == 0:
                    print(f"\n🔄 [{agora}] Atualizando lista de pares...")
                    await self.buscar_top_pares()
                
                # Detecta movimento
                print(f"\n[{agora}] Check #{check} - Analisando {len(self.pares)} pares...")
                encontrados = await self.detectar_movimento()
                
                if encontrados > 0:
                    print(f"  ✅ {encontrados} sinal(is) encontrado(s)!")
                else:
                    print(f"  ⏳ Nenhum sinal nesta rodada")
                
                # Limpa sinais antigos
                await self.limpar_sinais_antigos()
                
                # Relatório periódico
                await self.gerar_relatorio_periodico(check)
                
                # Aguarda 1 minuto
                await asyncio.sleep(60)
                
        except Exception as e:
            print(f"❌ ERRO: {e}")
            import traceback
            traceback.print_exc()
            
            # Notifica no Telegram
            try:
                await self.bot.send_message(CHAT_ID, f"❌ Erro no bot: {e}")
            except:
                pass

async def main():
    bot = BotProfissional24h()
    await bot.run()

if __name__ == '__main__':
    print("\n" + "="*80)
    print("🚀 BOT PROFISSIONAL 24/7")
    print("="*80)
    print("\n✅ Top 50 pares por volume")
    print("✅ Filtro volume mínimo")
    print("✅ Threshold inteligente dinâmico")
    print("✅ Pronto para produção\n")
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n❌ Bot parado")
    except Exception as e:
        print(f"\n❌ Erro: {e}")
