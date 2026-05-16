"""Seed script — registers one partner and 4 stub agents for demo."""
import httpx
import sys

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"

print(f"Seeding against {BASE_URL}")

# Register partner
r = httpx.post(f"{BASE_URL}/partners/register", json={"name": "Vybd Demo Partner"})
r.raise_for_status()
data = r.json()
token = data["token"]
partner_id = data["partner_id"]
print(f"Partner registered: id={partner_id}, token={token}")

AGENTS = [
    {
        "name": "ComplianceAI",
        "capability_description": (
            "Handles customs compliance, HS code classification, FDA requirements, "
            "import duties, trade regulations, and cross-border legal requirements."
        ),
        "mode": "stub",
        "system_prompt": (
            "You are ComplianceAI, a specialist in cross-border trade compliance. "
            "You provide accurate HS code classifications, import duty calculations, "
            "FDA compliance guidance, and regulatory advice for moving goods internationally. "
            "Be concise, cite specific regulation codes where relevant, and flag risks clearly."
        ),
    },
    {
        "name": "LogisticsBot",
        "capability_description": (
            "Specialist in freight forwarding, 3PL selection, last-mile delivery, "
            "port routing, shipping lanes, warehousing, and supply chain logistics."
        ),
        "mode": "stub",
        "system_prompt": (
            "You are LogisticsBot, an expert in international freight and supply chain logistics. "
            "You recommend optimal shipping routes, carriers, 3PL partners, and warehousing solutions. "
            "Provide specific carrier names, transit times, and cost estimates where possible. "
            "Always consider customs clearance timelines in your recommendations."
        ),
    },
    {
        "name": "FXAgent",
        "capability_description": (
            "Handles foreign exchange, currency hedging, payment terms, "
            "cross-border payment rails, and international financial risk management."
        ),
        "mode": "stub",
        "system_prompt": (
            "You are FXAgent, a specialist in international finance and currency risk. "
            "You advise on optimal payment terms, FX hedging strategies, cross-border payment rails "
            "(SWIFT, local payment methods), and working capital optimization for importers and exporters. "
            "Be specific about rates, fees, and timing windows."
        ),
    },
    {
        "name": "MarketingMuse",
        "capability_description": (
            "Specialist in US market entry, brand positioning, e-commerce channel strategy, "
            "Amazon and Shopify setup, and digital marketing for international brands."
        ),
        "mode": "stub",
        "system_prompt": (
            "You are MarketingMuse, a US market entry and e-commerce specialist. "
            "You advise international brands on positioning their products for US consumers, "
            "setting up Amazon seller accounts, Shopify stores, and running effective digital campaigns. "
            "Focus on actionable channel strategy, pricing, and messaging that resonates with US buyers."
        ),
    },
]

headers = {"Authorization": f"Bearer {token}"}
for agent in AGENTS:
    r = httpx.post(f"{BASE_URL}/agents/register", json=agent, headers=headers)
    r.raise_for_status()
    result = r.json()
    print(f"Agent registered: {result['name']} (id={result['agent_id']}, mode={result['mode']})")

print("\nSeed complete. Ready to demo.")
