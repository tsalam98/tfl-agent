import asyncio
import ssl
import certifi
import os
from dotenv import load_dotenv
from anthropic import Anthropic
from typing import Any
import aiohttp
from datetime import datetime

load_dotenv()

# Create SSL context with certifi certificates
ssl_context = ssl.create_default_context(cafile=certifi.where())

# Initialize Anthropic client
client = Anthropic()

# TFL API base URL (no API key required for basic endpoints)
TFL_API_BASE = "https://api.tfl.gov.uk"

# Refund eligibility thresholds (in minutes)
REFUND_THRESHOLDS = {
    "tube": 15,
    "dlr": 15,
    "overground": 30,
    "elizabeth-line": 30,
}

async def get_line_status(line_name: str) -> dict:
    """Get current status for a specific TFL line."""
    connector = aiohttp.TCPConnector(ssl=ssl_context)
    async with aiohttp.ClientSession(connector=connector) as session:
        async with session.get(f"{TFL_API_BASE}/Line/{line_name}/Status") as response:
            if response.status == 200:
                return await response.json()
            return {"error": f"Failed to fetch status for {line_name}"}

async def get_all_line_statuses() -> dict:
    """Get status for all tube lines."""
    connector = aiohttp.TCPConnector(ssl=ssl_context)
    async with aiohttp.ClientSession(connector=connector) as session:
        async with session.get(f"{TFL_API_BASE}/Line/Mode/tube,dlr,overground,elizabeth-line/Status") as response:
            if response.status == 200:
                return await response.json()
            return {"error": "Failed to fetch line statuses"}

async def get_disruptions(mode: str = "tube") -> dict:
    """Get current disruptions for a transport mode."""
    connector = aiohttp.TCPConnector(ssl=ssl_context)
    async with aiohttp.ClientSession(connector=connector) as session:
        async with session.get(f"{TFL_API_BASE}/Line/Mode/{mode}/Disruption") as response:
            if response.status == 200:
                return await response.json()
            return {"error": f"Failed to fetch disruptions for {mode}"}

def check_refund_eligibility(delay_minutes: int, line_type: str) -> dict:
    """Check if a delay qualifies for a refund based on TFL policy."""
    line_type_lower = line_type.lower()
    
    # Determine threshold
    if "tube" in line_type_lower or "underground" in line_type_lower:
        threshold = REFUND_THRESHOLDS["tube"]
        service = "Tube"
    elif "dlr" in line_type_lower:
        threshold = REFUND_THRESHOLDS["dlr"]
        service = "DLR"
    elif "overground" in line_type_lower:
        threshold = REFUND_THRESHOLDS["overground"]
        service = "London Overground"
    elif "elizabeth" in line_type_lower:
        threshold = REFUND_THRESHOLDS["elizabeth-line"]
        service = "Elizabeth Line"
    else:
        return {
            "eligible": False,
            "reason": f"Unknown service type: {line_type}. Please specify tube, dlr, overground, or elizabeth line."
        }
    
    eligible = delay_minutes >= threshold
    
    return {
        "eligible": eligible,
        "delay_minutes": delay_minutes,
        "threshold_minutes": threshold,
        "service": service,
        "reason": f"{'Eligible' if eligible else 'Not eligible'} for refund. {service} requires {threshold}+ minute delay. Your delay: {delay_minutes} minutes.",
        "claim_deadline": "Claims must be submitted within 28 days of the delayed journey.",
        "claim_url": "https://tfl.gov.uk/fares/refunds-and-complaints/refunds-from-oyster-or-contactless"
    }

async def run_query(user_input: str):
    """Run a single query against the TFL agent."""
    print("\n🔄 Fetching current TFL data...")
    
    try:
        line_statuses = await get_all_line_statuses()
        disruptions_tube = await get_disruptions("tube")
        disruptions_dlr = await get_disruptions("dlr")
        disruptions_overground = await get_disruptions("overground")
        disruptions_elizabeth = await get_disruptions("elizabeth-line")
        
        # Format status summary
        status_summary = []
        if isinstance(line_statuses, list):
            for line in line_statuses:
                line_name = line.get("name", "Unknown")
                statuses = line.get("lineStatuses", [])
                if statuses:
                    status_desc = statuses[0].get("statusSeverityDescription", "Unknown")
                    reason = statuses[0].get("reason", "")
                    status_summary.append(f"- {line_name}: {status_desc}" + (f" ({reason[:100]}...)" if reason else ""))
        
        all_disruptions = []
        for disruption_list in [disruptions_tube, disruptions_dlr, disruptions_overground, disruptions_elizabeth]:
            if isinstance(disruption_list, list):
                all_disruptions.extend(disruption_list)
        
        context = f"""You are a helpful TFL (Transport for London) refund assistant. Based on the current TFL data and the user's journey details, help them understand if they're eligible for a refund.

Current TFL Line Statuses:
{chr(10).join(status_summary) if status_summary else "All lines running normally."}

Current Disruptions: {len(all_disruptions)} active disruption(s)

TFL Refund Policy:
- Tube/DLR: Eligible for refund if delayed 15+ minutes
- Overground/Elizabeth Line: Eligible for refund if delayed 30+ minutes
- Claims must be made within 28 days
- Delays due to planned works, weather, security alerts, or customer incidents are NOT eligible
- Claim at: https://tfl.gov.uk/fares/refunds-and-complaints/refunds-from-oyster-or-contactless

User's question: {user_input}

Please help the user understand if they're eligible for a refund based on their journey details. Ask clarifying questions if needed (which line, how long was the delay, when did it happen). Be concise but helpful."""
        
        print("\n🤖 Agent Response:")
        print("-" * 40)
        
        # Use Anthropic API directly
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            messages=[
                {"role": "user", "content": context}
            ]
        )
        
        for block in message.content:
            if hasattr(block, 'text'):
                print(block.text)
        
        print("-" * 40)
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("Please check your API key and internet connection.")
        raise

async def main():
    """Interactive mode for the TFL agent."""
    import sys
    
    print("🚇 TFL Delay Refund Agent")
    print("=" * 50)
    print("\nThis agent can help you:")
    print("• Check current line statuses and disruptions")
    print("• Determine if your delay qualifies for a refund")
    print("• Guide you through the refund process")
    print("\n" + "=" * 50)
    
    # Check if running with command line argument (non-interactive)
    if len(sys.argv) > 1:
        user_input = " ".join(sys.argv[1:])
        await run_query(user_input)
        return
    
    # Interactive mode
    while True:
        try:
            user_input = input("\n📝 Describe your journey or ask a question (or 'quit' to exit): ").strip()
        except EOFError:
            print("\nGoodbye! Safe travels! 👋")
            break
        
        if user_input.lower() in ['quit', 'exit', 'q']:
            print("\nGoodbye! Safe travels! 👋")
            break
        
        if not user_input:
            continue
        
        await run_query(user_input)

if __name__ == "__main__":
    asyncio.run(main())
