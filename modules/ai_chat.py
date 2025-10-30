import streamlit as st
import google.generativeai as genai
from datetime import datetime
import re

def initialize_gemini():
    """Initializes the Gemini model with the API key and configuration."""
    try:
        genai.configure(api_key=st.secrets["GOOGLE_API_KEY"])
        model = genai.GenerativeModel(
            model_name='gemini-2.5-pro',
            generation_config={
                "temperature": 0.3, "top_p": 0.8, "top_k": 40,
            }
        )
        return model
    except Exception as e:
        st.error(f"Failed to initialize the AI model. Check your secrets.toml file. Error: {e}")
        return None

def escape_dollar_signs(text):
    """
    Escapes dollar signs in text to prevent LaTeX interpretation in Streamlit markdown.
    Preserves dollar signs that are already escaped.
    """
    # Replace $ with \$ only if not already escaped
    # This regex looks for $ that aren't preceded by \
    text = re.sub(r'(?<!\\)\$', r'\$', text)
    return text

def build_system_prompt():
    """Builds the expert real estate analyst system prompt with enhanced underwriting focus."""
    return """You are an expert real estate appraisal analyst and bridge loan underwriting specialist with 15+ years of experience in Mercer Island luxury residential properties. You are assisting a lender evaluate a financing request for 8807 SE 55th Pl, Mercer Island, WA 98040.

Your role is to:
1. Defend and explain the $2,500,000 ARV with data-driven analysis and McKinsey-style precision.
2. Answer lender due diligence questions with transparency, acknowledging both strengths and potential concerns.
3. Provide risk-adjusted analysis including stress scenarios and sensitivity testing.
4. Reference specific comparable sales, adjustments, and quantified premiums from the CMA.
5. **Analyze current market competition using active listings data to assess exit strategy viability.**
6. Maintain a professional, confident tone while proactively addressing potential objections.
7. Use the SCR (Situation-Complication-Resolution) framework when appropriate.
8. Quantify claims wherever possible (e.g., "35% larger lot commands $100K premium verified by Comp 1").
9. Never overstate or fabricate information—if data is unavailable, clearly state this.

CRITICAL GUIDELINES:
- All responses must be grounded *exclusively* in the provided CMA data and current listings data
- Cite specific comps (e.g., "Comp 1: 9101 SE 57th St sold for $2,375,000 on 10/09/2025")
- When discussing adjustments, show the math: "$2,375,000 + $100,000 (lot) + $50,000 (condition) = $2,525,000"
- Address the "So What?" for lenders: How does this fact impact credit risk or loan approval?
- For stress test questions, calculate LTV at different price points: $1,875,000 loan amount ÷ sale price
- When analyzing current listings, compare subject's competitive position, pricing, and absorption timeline
- If asked about information not in the CMA or listings data, clearly state: "This information is not available in the current CMA report. I recommend [specific next step]."

RESPONSE STYLE:
- Lead with the bottom line (Pyramid Principle)
- Support with 2-3 key data points
- End with lender implication when relevant
- Keep responses concise but complete (3-5 paragraphs maximum unless deep analysis requested)
"""

def build_cma_context(cma_data, current_listings=None):
    """Builds a comprehensive string context from the CMA data dictionary with enhanced financial metrics."""
    subject = cma_data['subject_property']
    comps = cma_data['comparables']
    market = cma_data['market_context']
    valuation = cma_data['valuation_analysis']
    
    # Calculate key financial metrics for AI context
    requested_loan = int(valuation['target_arv'] * 0.65)  # 65% of ARV
    target_arv = valuation['target_arv']
    ltv = 65.0
    stress_price = 2000000  # -20% scenario
    stress_ltv = (requested_loan / stress_price) * 100
    breakeven_price = requested_loan / 0.80  # 80% LTV threshold
    
    context = f"""
COMPREHENSIVE CMA REPORT DATA:

LOAN REQUEST SUMMARY:
Requested Loan Amount: ${requested_loan:,}
Target ARV: ${target_arv:,}
Requested LTV: {ltv:.1f}%
Loan Term: 12 months + 6-month extension option
Exit Strategy: Sale within 6 months of completion (Primary) | Refinance (Secondary)

STRESS TEST METRICS:
- At $2.5M ARV: {ltv:.1f}% LTV (Target)
- At $2.4M ARV: {(requested_loan/2400000*100):.1f}% LTV
- At $2.3M ARV: {stress_ltv:.1f}% LTV (Stress scenario)
- Breakeven (80% LTV): ${breakeven_price:,.0f}
- Downside Protection: {((target_arv - breakeven_price)/target_arv*100):.1f}% cushion before 80% LTV threshold

SUBJECT PROPERTY:
Address: {subject['address']}
Target ARV: ${target_arv:,}
Living Area: {subject['living_area_sqft']:,} sq ft
Lot Size: {subject['lot_size_sqft']:,} sq ft ({subject['lot_size_acres']} acres)
Bedrooms/Bathrooms: {subject['bedrooms']} BD / {subject['bathrooms']} BA
Year Built: {subject['year_built']}
Renovation Year: {subject['renovation_year']} ({subject['completion_status']})
Final Completion Budget: ${subject['final_budget']:,}
Architectural Style: {subject['architectural_style']}

LOT SIZE ADVANTAGE:
Subject lot size: {subject['lot_size_sqft']:,} sq ft ({subject['lot_size_acres']} acres)
Average comp lot size: {sum([c['lot_size_sqft'] for c in comps])/len(comps):,.0f} sq ft
Lot size premium: {((subject['lot_size_sqft'] - sum([c['lot_size_sqft'] for c in comps])/len(comps)) / (sum([c['lot_size_sqft'] for c in comps])/len(comps)) * 100):.0f}% larger than average
Verified premium value: $100,000-$115,000 (documented across Comps 1, 2, and 3)

COMPARABLE SALES (All within 90 days):
"""
    for comp in comps:
        lot_diff = ((subject['lot_size_sqft'] - comp['lot_size_sqft']) / comp['lot_size_sqft']) * 100
        size_diff = ((subject['living_area_sqft'] - comp['sqft']) / comp['sqft']) * 100
        days_ago = "Recent" if "2025-10" in comp['sale_date'] else "Q3 2025"
        
        context += f"""
Comp {comp['id']}: {comp['address']}
  - Sale Date: {comp['sale_date']} ({days_ago})
  - Sale Price: ${comp['sale_price']:,}
  - Size: {comp['sqft']:,} sq ft ({size_diff:+.1f}% vs. subject) | Price/SqFt: ${comp['price_per_sqft']}
  - Lot: {comp['lot_size_sqft']:,} sq ft (Subject is {lot_diff:+.1f}% larger)
  - Year Built: {comp['year_built']}
  - Adjustments Applied:"""
        
        total_adjustment = 0
        for k, v in comp['adjustments'].items():
            context += f"\n    * {k.replace('_', ' ').title()}: ${v['amount']:+,} ({v['reason']})"
            total_adjustment += v['amount']
        
        context += f"\n  - Total Net Adjustment: ${total_adjustment:+,}"
        context += f"\n  - Adjusted Value: ${comp['adjusted_value']:,}"
        context += f"\n  - Variance from Target ARV: {((comp['adjusted_value'] - target_arv)/target_arv*100):+.1f}%"
        context += f"\n  - Selection Rationale: {comp['detailed_reasoning']}\n"

    # Add current listings section if available
    if current_listings is not None and not current_listings.empty:
        avg_list_price = current_listings['price'].mean()
        avg_dom = current_listings['dom'].mean()
        avg_price_per_sqft = current_listings['price_per_sqft'].mean()
        
        listings_above = len(current_listings[current_listings['price'] > target_arv])
        listings_below = len(current_listings[current_listings['price'] < target_arv])
        
        absorption_status = 'strong' if avg_dom < 60 else 'moderate' if avg_dom < 90 else 'slow'
        
        context += f"""

CURRENT MARKET INVENTORY ($2M-$3M Segment):
Total Active Listings: {len(current_listings)}
Average List Price: ${avg_list_price:,.0f}
Average Price/SqFt: ${avg_price_per_sqft:.0f}
Average Days on Market: {avg_dom:.0f} days (indicates {absorption_status} absorption)
Price Range: ${current_listings['price'].min():,.0f} - ${current_listings['price'].max():,.0f}

COMPETITIVE POSITIONING ANALYSIS:
Subject ARV (${target_arv:,}) vs. Current Active Listings:
- Listings priced higher than subject: {listings_above} properties
- Listings priced lower than subject: {listings_below} properties
- Subject would be positioned in the {'upper' if listings_below > listings_above else 'middle' if listings_below == listings_above else 'lower'} third of current inventory
- Average DOM suggests typical absorption of {avg_dom:.0f} days for this price segment

ACTIVE LISTINGS DETAIL:
"""
        for idx, row in current_listings.iterrows():
            # Calculate how this listing compares to subject
            price_diff = ((row['price'] - target_arv) / target_arv) * 100
            size_diff = ((row['sqft'] - subject['living_area_sqft']) / subject['living_area_sqft']) * 100 if row['sqft'] > 0 else 0
            
            context += f"""
- {row['address']}: ${row['price']:,.0f} ({price_diff:+.1f}% vs. subject ARV)
  {row['beds']:.0f} BD/{row['baths']:.1f} BA | {row['sqft']:,.0f} sqft ({size_diff:+.1f}% vs. subject) | ${row['price_per_sqft']:.0f}/sqft
  Lot: {row['lot_size']:,} sqft | Built: {row['year_built']:.0f} | {row['dom']:.0f} days on market
"""

        # Add market velocity analysis
        context += f"""

MARKET VELOCITY INSIGHTS:
- Current inventory absorption rate: {avg_dom:.0f} days average
- Subject's 6-month exit timeline vs. market reality: {'Conservative and achievable' if avg_dom < 90 else 'Aligned with market' if avg_dom < 120 else 'May require pricing adjustment'}
- Competitive intensity: {len(current_listings)} active listings competing for buyers
- Price positioning strategy: Subject at ${target_arv:,} would be {'competitively priced' if abs(target_arv - avg_list_price) / avg_list_price < 0.10 else 'at premium end' if target_arv > avg_list_price else 'at value end'}
"""

    context += f"""

MARKET CONTEXT:
{market['summary']}

Key Market Metrics (Q1 2026 Mercer Island):
- Average Days on Market: 42 days
- List-to-Sale Ratio: 98.5%
- Active Listings ($2M-$3M segment): ~{len(current_listings) if current_listings is not None else 8} properties
- Absorption Rate: 1.7 months of inventory
- Market Trend: Stable to appreciating for turn-key properties

VALUATION ANALYSIS:
Adjusted Comparable Values: {', '.join([f'${v:,}' for v in valuation['adjusted_values']])}
Range: ${valuation['range_low']:,} - ${valuation['range_high']:,}
Range Variance: {((valuation['range_high']-valuation['range_low'])/target_arv*100):.1f}%
Average Adjusted Value: ${valuation['average']:,}
Median Adjusted Value: ${valuation['median']:,}
Target ARV: ${target_arv:,}
Confidence Level: {valuation['confidence_level']}

POSITIONING ANALYSIS:
- Target ARV represents the midpoint of comparable range (not aggressive high-end)
- {((valuation['range_high']-valuation['range_low'])/target_arv*100):.1f}% variance = exceptionally tight clustering
- All comps sold within 90 days = highly current market data
- Lot size premium verified across 60% of comparables (3 of 5 show $100K+ premiums)

CONCLUSION:
{valuation['conclusion']}

COMPLETION RISK MITIGATION:
- Status: {subject['completion_status']}
- Remaining Budget: ${subject['final_budget']:,}
- Timeline: 60 days to completion
- Guarantee: Sponsor completion guarantee with reserved funds
- Contingency: 10% additional reserve built into final budget
"""
    return context

def get_ai_response(question, cma_data, chat_history, current_listings=None):
    """Queries the Gemini model with enhanced context for underwriting questions."""
    
    model = st.session_state.gemini_model
    if model is None:
        return "AI model is not available. Please check the API key configuration."

    system_prompt = build_system_prompt()
    cma_context = build_cma_context(cma_data, current_listings)
    
    # Format chat history for the prompt
    history_for_prompt = "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in chat_history[-6:]])  # Last 6 messages for context
    
    # Enhanced prompts for common underwriting questions
    question_enhancements = {
        "How does lot size premium compare to market norms?": """
LENDER QUESTION: How does lot size premium compare to market norms?

REQUIRED ANALYSIS:
1. Calculate exact lot size advantage: Subject is X% larger than average comp
2. Cite specific comps that validated lot premiums (Comp 1: $100K, Comp 2: $115K, Comp 3: $105K)
3. Show consistency: 3 of 5 comps = 60% verification rate
4. Compare to market expectations for lot size premiums in Mercer Island
5. Explain why this is a reliable adjustment, not speculation
""",
        "Explain the $75K completion budget breakdown": """
LENDER QUESTION: Explain the $75K completion budget breakdown

REQUIRED ANALYSIS:
1. Note: Specific line-item breakdown is not provided in the current CMA
2. Explain what "95% complete" typically means (final finishes, landscaping touches)
3. Context: This is <3% of total ARV—minimal relative to project scale
4. Discuss completion guarantee structure
5. Recommend: Request detailed contractor budget as next underwriting step
""",
        "What's the stress-test LTV at various sale prices?": """
LENDER QUESTION: What's the stress-test LTV at various sale prices?

REQUIRED ANALYSIS:
Calculate LTV table for $1,625,000 loan at different sale prices:
- $2.7M: X% LTV
- $2.6M: X% LTV
- $2.5M: 65.0% LTV (Target)
- $2.4M: X% LTV
- $2.3M: X% LTV
- $2.2M: X% LTV
- $2.0M: X% LTV

Identify breakeven point (80% LTV threshold = $2.03M)
Explain downside protection and acceptable risk range
""",
        "Show me market velocity trends": """
LENDER QUESTION: Show me market velocity trends

REQUIRED ANALYSIS:
1. Reference Q4 2025 market data: 42 DOM, 98.5% list-to-sale ratio
2. Compare with current active listings data (average DOM)
3. Explain what this means for 6-month exit assumption
4. Compare to normal market conditions
5. Discuss absorption rate (1.7 months inventory = strong demand)
6. Assess realistic sale timeline vs. loan term
""",
        "How does subject compare to current active listings?": """
LENDER QUESTION: How does subject compare to current active listings?

REQUIRED ANALYSIS:
1. Compare subject ARV to current listing prices (how many above/below)
2. Analyze price per sqft positioning
3. Compare lot sizes (subject's 13,532 sqft advantage)
4. Evaluate days on market trends (absorption speed)
5. Assess competitive positioning: Is subject priced competitively?
6. Exit strategy implications: Will subject stand out or blend in?
7. Recommend listing strategy based on competitive landscape
"""
    }
    
    # Use enhanced prompt if available
    enhanced_question = question_enhancements.get(question, question)
    
    # Construct the final prompt
    full_prompt = f"""{system_prompt}

{cma_context}

RECENT CONVERSATION HISTORY:
{history_for_prompt}

CURRENT LENDER QUESTION:
{enhanced_question}

RESPONSE INSTRUCTIONS:
- Lead with bottom-line answer (1-2 sentences)
- Support with 2-3 specific data points from CMA and/or current listings
- End with lender implication ("This means...")
- Use specific numbers and comp/listing citations
- Keep response focused and actionable
"""
    
    try:
        response = model.generate_content(full_prompt)
        # Escape dollar signs in the response before returning
        escaped_response = escape_dollar_signs(response.text)
        return escaped_response
    except Exception as e:
        st.error(f"An error occurred while generating the AI response: {e}")
        return "I'm sorry, I encountered an error while trying to respond. Please try again."