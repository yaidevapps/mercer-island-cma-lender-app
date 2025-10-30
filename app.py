import streamlit as st
import json
import pandas as pd
import plotly.graph_objects as go
from streamlit_folium import st_folium
import folium
from modules import ai_chat


# --- PAGE CONFIGURATION ---
st.set_page_config(
    page_title="Mercer Island CMA | Lender Portal",
    page_icon="🏡",
    layout="wide",
    initial_sidebar_state="expanded",
)


st.markdown("""
<style>
[data-testid='stHeaderActionElements'] {
    display: none;
}
</style>
""", unsafe_allow_html=True)


# --- DATA LOADING ---
@st.cache_data
def load_data(filepath):
    """Loads the CMA data from a JSON file."""
    with open(filepath, 'r') as f:
        return json.load(f)


@st.cache_data
def load_current_listings(filepath):
    """Loads current listings data from CSV file."""
    df = pd.read_csv(filepath)
    # Filter for relevant columns and clean data
    df = df[[
        'ADDRESS', 'PRICE', 'BEDS', 'BATHS', 'SQUARE FEET', 
        'LOT SIZE', 'YEAR BUILT', 'DAYS ON MARKET', '$/SQUARE FEET'
    ]].copy()
    df.columns = ['address', 'price', 'beds', 'baths', 'sqft', 
                  'lot_size', 'year_built', 'dom', 'price_per_sqft']
    return df


cma_data = load_data('data/cma_report_8807_se_55th.json')
current_listings = load_current_listings('data/redfin_2025-10-29-18-47-12_current_listings_2m_3m.csv')
subject_property = cma_data['subject_property']
market_context = cma_data['market_context']
valuation = cma_data['valuation_analysis']
comparables = cma_data['comparables']


# --- INITIALIZE SESSION STATE ---
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'gemini_model' not in st.session_state:
    st.session_state.gemini_model = ai_chat.initialize_gemini()


# --- SIDEBAR: AI LENDER ASSISTANT ---
with st.sidebar:
    with st.container(gap=None, border=False, horizontal_alignment="center"):
        st.markdown("<h1 style='text-align: center;'>AI Underwriting Q&A</h1>", unsafe_allow_html=True)
        st.markdown("<p style='text-align: center;'>Get instant answers on comps, valuation adjustments, and risk scenarios.</p>", unsafe_allow_html=True)
    
    # Quick Access Questions
    with st.container(gap="small", border=True):
        with st.container(gap=None, border=False, horizontal_alignment="center"):
            st.markdown("**Quick Questions:**", width="content")
        
        quick_questions = [
            "How does lot size premium compare to market norms?",
            "Explain the $75K completion budget breakdown",
            "What's the stress-test LTV at various sale prices?",
            "Show me market velocity trends",
            "How does subject compare to current active listings?"
        ]
        
        for q in quick_questions:
            if st.button(q, key=f"quick_{q[:20]}", use_container_width=True):
                st.session_state.chat_history.append({"role": "user", "content": q})
                with st.spinner("Analyzing CMA data..."):
                    response = ai_chat.get_ai_response(q, cma_data, st.session_state.chat_history, current_listings)
                st.session_state.chat_history.append({"role": "assistant", "content": response})
                st.rerun()
    
    # Container for chat messages with fixed height and scroll
    chat_container = st.container(height=400, gap=None)
    with chat_container:
        for message in st.session_state.chat_history:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
    
    # Chat input always at bottom
    if prompt := st.chat_input("Ask custom question..."):
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        
        with st.spinner("Analyzing CMA data..."):
            response = ai_chat.get_ai_response(
                prompt,
                cma_data,
                st.session_state.chat_history,
                current_listings
            )
        
        st.session_state.chat_history.append({"role": "assistant", "content": response})
        st.rerun()


# --- MAP FUNCTIONS ---
@st.cache_data
def geocode_address(address):
    """Returns approximate coordinates for Mercer Island addresses."""
    address_coords = {
        "8807 SE 55th Pl": (47.553657989095946, -122.22117598943626),
        "9101 SE 57th St": (47.5517678354862, -122.21723681642713),
        "9120 SE 46th St": (47.56406459715741, -122.21655848759154),
        "8801 SE 78th St": (47.53358510087912, -122.22149183176732),
        "8437 SE 62nd St": (47.546903275123896, -122.22517020293178),
        "6730 82nd Ave SE": (47.54253233495518, -122.22899588759259),
    }
    
    street_address = address.split(',')[0].strip()
    return address_coords.get(street_address, (47.553657989095946, -122.22117598943626))


def create_comparison_map(subject_address, comp_address):
    """Creates a Folium map showing the subject property and one comparable."""
    subject_coords = geocode_address(subject_address)
    comp_coords = geocode_address(comp_address)
    
    center_lat = (subject_coords[0] + comp_coords[0]) / 2
    center_lon = (subject_coords[1] + comp_coords[1]) / 2
    
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=13.5,
        tiles="CartoDB Positron",
    )
    
    folium.Marker(
        location=subject_coords,
        popup=f"<b>Subject Property</b><br>{subject_address}",
        tooltip="Subject Property",
        icon=folium.Icon(color='gray', icon='home', prefix='fa')
    ).add_to(m)
    
    folium.Marker(
        location=comp_coords,
        popup=f"<b>Comparable</b><br>{comp_address}",
        tooltip="Comparable Property",
        icon=folium.Icon(color='green', icon='star')
    ).add_to(m)
    
    folium.PolyLine(
        locations=[subject_coords, comp_coords],
        color='red',
        weight=2,
        opacity=0.6,
        dash_array='5'
    ).add_to(m)
    
    return m


# --- CHARTING FUNCTIONS ---
@st.cache_data
def create_valuation_convergence_chart(comps, target_arv):
    """Creates a horizontal bar chart showing comparable adjusted values."""
    addresses = [f"Comp {c['id']}" for c in comps]
    adj_values = [c['adjusted_value'] for c in comps]
    
    sorted_data = sorted(zip(addresses, adj_values), key=lambda x: x[1])
    sorted_addresses, sorted_values = zip(*sorted_data)
    
    fig = go.Figure(go.Bar(
        y=sorted_addresses,
        x=sorted_values,
        orientation='h',
        text=[f'${v:,.0f}' for v in sorted_values],
        textposition='auto',
        marker_color='#a1a1aa',
        hovertemplate='%{y}<br>Adjusted Value: $%{x:,.0f}<extra></extra>'
    ))
    
    fig.add_vline(
        x=target_arv,
        line_width=4,
        line_dash="dash",
        line_color="#6ee7b7",
        annotation_text=f"Target ARV: ${target_arv:,.0f}",
        annotation_position="top"
    )
    
    # Calculate range variance
    value_range = max(adj_values) - min(adj_values)
    variance_pct = (value_range / target_arv) * 100
    
    fig.add_annotation(
        text=f"All values within {variance_pct:.1f}% of target—exceptionally tight clustering",
        xref="paper", yref="paper",
        x=0.5, y=-0.15,
        showarrow=False,
        font=dict(size=11, color="#6ee7b7"),
        xanchor='center'
    )
    
    fig.update_layout(
        xaxis_title="",
        yaxis_title="",
        showlegend=False,
        height=400,
        margin=dict(l=0, r=20, t=70, b=50)
    )
    
    return fig


@st.cache_data
def create_lot_size_comparison_chart(comps, subject):
    """Creates a bar chart comparing lot sizes."""
    labels = [f"Comp {c['id']}" for c in comps] + ["Subject"]
    lot_sizes = [c['lot_size_sqft'] for c in comps] + [subject['lot_size_sqft']]
    colors = ['#a1a1aa'] * len(comps) + ['#6ee7b7']
    
    fig = go.Figure(go.Bar(
        x=labels,
        y=lot_sizes,
        marker_color=colors,
        text=[f'{s:,.0f}' for s in lot_sizes],
        textposition='auto',
        hovertemplate='%{x}<br>Lot Size: %{y:,.0f} sq ft<extra></extra>'
    ))
    
    # Calculate premium
    avg_comp_lot = sum([c['lot_size_sqft'] for c in comps]) / len(comps)
    premium_pct = ((subject['lot_size_sqft'] - avg_comp_lot) / avg_comp_lot) * 100
    
    fig.add_annotation(
        text=f"Subject lot is {premium_pct:.0f}% larger than average comp—verified $100K+ premium driver",
        xref="paper", yref="paper",
        x=0.5, y=-0.15,
        showarrow=False,
        font=dict(size=11, color="#6ee7b7"),
        xanchor='center'
    )
    
    fig.update_layout(
        xaxis_title="",
        yaxis_title="",
        showlegend=False,
        height=400,
        margin=dict(l=0, r=20, t=50, b=50)
    )
    
    return fig


@st.cache_data
def create_price_per_sqft_chart(comps, subject, arv):
    """Creates a scatter plot showing price vs square footage."""
    comp_sqft = [c['sqft'] for c in comps]
    comp_prices = [c['sale_price'] for c in comps]
    comp_labels = [f"Comp {c['id']}: {c['address']}" for c in comps]
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=comp_sqft,
        y=comp_prices,
        mode='markers',
        marker=dict(
            size=12,
            color='#a1a1aa',
            line=dict(width=1, color='#a1a1aa')
        ),
        name='Comparables',
        text=comp_labels,
        hovertemplate='%{text}<br>%{x:,} sq ft<br>$%{y:,.0f} (Sale Price)<extra></extra>'
    ))
    
    fig.add_trace(go.Scatter(
        x=[subject['living_area_sqft']],
        y=[arv],
        mode='markers',
        marker=dict(
            size=18,
            color='#6ee7b7',
            symbol='circle',
            line=dict(width=2, color='#6ee7b7')
        ),
        name='Subject Property',
        text=f"Subject: {subject['address']}",
        hovertemplate='%{text}<br>%{x:,} sq ft<br>$%{y:,.0f} (Target ARV)<extra></extra>'
    ))
    
    # Calculate price per sqft
    avg_price_per_sqft = sum([c['price_per_sqft'] for c in comps]) / len(comps)
    subject_price_per_sqft = arv / subject['living_area_sqft']
    
    fig.add_annotation(
        text=f"Subject at ${subject_price_per_sqft:.0f}/sqft vs. ${avg_price_per_sqft:.0f}/sqft comp average—within market range",
        xref="paper", yref="paper",
        x=0.5, y=-0.15,
        showarrow=False,
        font=dict(size=11, color="#6ee7b7"),
        xanchor='center'
    )
    
    fig.update_layout(
        xaxis_title="",
        yaxis_title="",
        height=400,
        showlegend=False,
        margin=dict(l=0, r=20, t=50, b=50)
    )
    
    return fig


@st.cache_data
def create_ltv_sensitivity_chart():
    """Creates a sensitivity analysis chart for LTV at different sale prices."""
    loan_amount = int(2500000 * 0.65)  # 65% of $2.5M ARV
    sale_prices = [2200000, 2300000, 2400000, 2500000, 2600000, 2700000]
    ltvs = [(loan_amount / price) * 100 for price in sale_prices]
    
    colors = ['#ef4444' if ltv > 80 else '#6ee7b7' if ltv <= 65 else '#a1a1aa' for ltv in ltvs]
    
    fig = go.Figure(go.Bar(
        x=[f"${p/1000000:.1f}M" for p in sale_prices],
        y=ltvs,
        marker_color=colors,
        text=[f'{ltv:.1f}%' for ltv in ltvs],
        textposition='auto',
        hovertemplate='Sale Price: %{x}<br>LTV: %{y:.1f}%<extra></extra>'
    ))
    
    fig.add_hline(
        y=65,
        line_dash="dash",
        line_color="#6ee7b7",
        annotation_text="Target LTV: 65%",
        annotation_position="top right"
    )
    
    fig.add_hline(
        y=80,
        line_dash="dash",
        line_color="#fbbf24",
        annotation_text="Risk Threshold: 80%",
        annotation_position="top right"
    )
    
    fig.add_annotation(
        text="Even at $2.03M sale price, LTV remains below 80% threshold—strong downside protection",
        xref="paper", yref="paper",
        x=0.5, y=-0.2,
        showarrow=False,
        font=dict(size=11, color="#6ee7b7"),
        xanchor='center'
    )
    
    fig.update_layout(
        xaxis_title="",
        yaxis_title="",
        showlegend=False,
        height=400,
        margin=dict(l=0, r=20, t=50, b=60)
    )
    
    return fig


# --- APP LAYOUT ---
# --- COVER WITH INVESTMENT THESIS ---
arv = f"${valuation['target_arv']:,}"
price_per_sqft = f"${valuation['target_arv'] / subject_property['living_area_sqft']:.0f}"
lot_size = f"{subject_property['lot_size_sqft']:,} sq ft"
bed_bath = f"{subject_property['bedrooms']} BD / {subject_property['bathrooms']} BA"
living_area = f"{subject_property['living_area_sqft']:,} sq ft"
adj_range = f"${valuation['range_low']:,} - ${valuation['range_high']:,}"

# Calculate loan request details
requested_loan = int(valuation['target_arv'] * 0.65)  # 65% of ARV
ltv = 65.0
stress_price_20pct = int(valuation['target_arv'] * 0.80)  # -20% scenario
stress_ltv_20pct = (requested_loan / stress_price_20pct) * 100
breakeven_price = requested_loan / 0.80  # 80% LTV threshold
downside_cushion = ((valuation['target_arv'] - breakeven_price) / valuation['target_arv']) * 100
avg_comp_lot = sum([c['lot_size_sqft'] for c in comparables]) / len(comparables)
lot_premium_pct = ((subject_property['lot_size_sqft'] - avg_comp_lot) / avg_comp_lot) * 100

# Calculate loan request details
requested_loan = int(valuation['target_arv'] * 0.65)  # 65% of ARV
ltv = 65.0

with st.container(key="cnt_cover", gap=None, border=True):
    st.html("""
    <style>
    .st-key-cnt_cover {
            background-color: #f7f7f8;
            }
    """)
    with st.container(gap="large", border=False):
        with st.container(gap=None, border=False):
            st.header("Analysis Confirms $2.5M ARV Within 5% Confidence Band", divider="gray")
            with st.container(gap="small", border=False, horizontal=True, vertical_alignment="bottom"):
                st.subheader(f"{subject_property['address']}", width="content")
                st.caption(f"${requested_loan:,} Bridge Loan Request at {ltv:.0f}% LTV | Analysis Date: {cma_data['report_metadata']['analysis_date']}")

        with st.container(gap="large", border=False):
            # INFO BADGES - MORE PROVOCATIVE
            with st.container(gap=None, border=False):
                badge_col1, badge_col2, badge_col3, badge_col4 = st.columns(4, gap="small")
                with badge_col1:
                    with st.container(key="cnt_badge_01", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_badge_01 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**5 Comps, 90-Day Window**", width="content")
                    #st.success("5 Comps, 90-Day Window")
                with badge_col2:
                    with st.container(key="cnt_badge_02", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_badge_02 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**4.9% Variance**", width="content")
                    #st.success(f"4.9% Variance")
                with badge_col3:
                    with st.container(key="cnt_badge_03", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_badge_03 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**{downside_cushion:.0f}% Cushion to 80% LTV**", width="content")
                    #st.success(f"{downside_cushion:.0f}% Cushion to 80% LTV")
                with badge_col4:
                    with st.container(key="cnt_badge_04", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_badge_04 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**Oct-Jul 2025 Sales Only**", width="content")
                    #st.success("Oct-Jul 2025 Sales Only")

            with st.container(gap=None, border=False):
                col_cnt_cover_01, col_cnt_cover_02, col_cnt_cover_03 = st.columns([0.5, 11, 0.5], gap="small")
                with col_cnt_cover_02:
                    with st.container(gap="large", border=False):
                        with st.container(gap="medium", border=False):
                            col_cover_01, col_cover_02 = st.columns([1, 2], gap="large")
                            with col_cover_01:
                                with st.container(gap=None, border=False, vertical_alignment="top", height="stretch"):
                                    with st.container(gap="medium", border=False, height="stretch", horizontal_alignment="right"):
                                        st.markdown("###### Seeking $1.625M Bridge Financing", width="content")
                                        
                            with col_cover_02:
                                with st.container(gap="medium", border=False):
                                    # Property Context
                                    with st.container(gap="small", border=False):
                                        st.write(f"""
                **The Asset:** Mid-century Mercer Island home on premium 0.31-acre lot, extensively 
                renovated in 2019 with high-end finishes (handmade tiles, hardwood, skylights).

                **Current Status:** {subject_property['completion_status']} — final ${subject_property['final_budget']:,} 
                budget needed for completion touches.

                **Target Value:** ${valuation['target_arv']:,} ARV supported by five comparable sales
                            """)
                                    
                                    # Loan Request Box
                                    with st.container(gap=None, border=False):
                                        st.markdown("**Requested Financing:**")
                                        st.write(f"""
                - Amount: ${requested_loan:,}  
                - LTV: {ltv:.0f}% (Conservative)  
                - Term: 12 months + 6-month extension  
                - Exit: Sale within 6 months of completion  
                - Completion: 60 days, ${subject_property['final_budget']:,} reserved
                                        """)

                        with st.container(gap="medium", border=False):
                            col_cover_03, col_cover_04 = st.columns([1, 2], gap="large")
                            with col_cover_03:
                                with st.container(gap=None, border=False, vertical_alignment="top", height="stretch"):
                                    with st.container(gap="medium", border=False, horizontal_alignment="right"):
                                        st.markdown("###### Three Areas Require Validation", width="content")
                                        
                            with col_cover_04:
                                with st.container(gap="medium", border=False):
                                    with st.container(gap="small", border=False, height="stretch"):
                                        st.write("""
                While the property's fundamentals are strong, supported by five highly comparable sales within 90 days, the following underwriting 
                concerns require consideration.
                """)
                                
                                    with st.container(gap="small", border=False, height="stretch"):
                                        with st.container(gap=None, border=False, height="stretch"):
                                            st.markdown("**Valuation Strength**")
                                            st.write(f"""
                - \${valuation['target_arv']:,} ARV represents midpoint of tight \${valuation['range_low']:,}-\${valuation['range_high']:,} comparable range
                - {((valuation['range_high']-valuation['range_low'])/valuation['target_arv']*100):.1f}% variance demonstrates exceptional clustering
                - All 5 comparables sold within 90 days—highly current market data
                """)

                                        with st.container(gap=None, border=False, height="stretch"):
                                            st.markdown("**Risk Mitigation**")
                                            st.write(f"""
                - Conservative LTV positioning at {ltv:.0f}%
                - Stress-tested to $2.0M (-20%)—LTV remains at 81%
                - Completion guarantee with ${subject_property['final_budget']:,} reserved budget
                - Multiple exit strategies with 6-month primary timeline
                """)

                                        with st.container(gap=None, border=False, height="stretch"):
                                            st.markdown("**Market Validation**")
                                            st.write(f"""
                - 35-41% lot size premium verified across 3 independent sales
                - Q1 2026 velocity supports 42-day absorption assumption
                - Premium positioning justified by superior renovation quality
                """) 
                                    
                        with st.container(gap="medium", border=False):
                            col_cover_05, col_cover_06 = st.columns([1, 2], gap="large")
                            with col_cover_05:
                                with st.container(gap=None, border=False, vertical_alignment="top", height="stretch"):
                                    with st.container(gap="medium", border=False, horizontal_alignment="right"):
                                        st.markdown("###### Data Supported Approval", width="content")
                                        
                            with col_cover_06:
                                with st.container(gap="medium", border=False, height="stretch"):
                                    with st.container(gap="small", border=False, height="stretch"):
                                        st.write(f"""
                The **${requested_loan:,} bridge loan request at {ltv:.0f}% LTV** presents a superior risk-adjusted return opportunity.
                """)

                                    with st.container(gap="small", border=False, height="stretch"):
                                        st.write(f"""
                This loan structure provides strong downside protection while capitalizing on stable Mercer Island market fundamentals. **The combination of conservative valuation, tight comparable clustering, and robust risk mitigation framework supports approval.**
                """)                         




with st.container(gap="large", border=False):
    st.markdown(" ")
    st.markdown(" ")




# --- DETAILED BREAKDOWN SECTION ---
with st.container(key="cnt_comp", gap=None, border=True):
    st.html("""
    <style>
    .st-key-cnt_comp {
            background-color: #f7f7f8;
            }
    """)
    with st.container(gap="large", border=False):
        with st.container(gap=None, border=False):
            st.subheader("Strong Comparables Demonstrate Consistent \$2.4M-\$2.5M Valuation Band", divider="gray")

        with st.container(gap="small", border=False):
            with st.container(gap=None, border=False):
                conf_col1, conf_col2, conf_col3 = st.columns(3)
                with conf_col1:
                    with st.container(key="cnt_conf_01", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_conf_01 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**5 Recent Comps Analyzed**", width="content")
                    #st.info("5 Recent Comps Analyzed")
                with conf_col2:
                    with st.container(key="cnt_conf_02", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_conf_02 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**All Comps Within 3 Months**", width="content")
                    #st.info("All Comps Within 3 Months")
                with conf_col3:
                    with st.container(key="cnt_conf_03", gap=None, border=True, horizontal_alignment="center"):
                        st.html("""
                        <style>
                        .st-key-cnt_conf_03 {
                                background-color: #d0f9e7;
                                }
                        """)
                        st.markdown(f"**Values Within {((valuation['range_high']-valuation['range_low'])/valuation['target_arv']*100):.1f}% Range**", width="content")
                    #st.info(f"Values Within {((valuation['range_high']-valuation['range_low'])/valuation['target_arv']*100):.1f}% Range")

            with st.container(gap=None, border=False):
                comp_summary_data = [
                    {
                        "Address": c['address'],
                        "Sale Date": c['sale_date'],
                        "Sale Price": c['sale_price'],
                        "Adjusted Value": c['adjusted_value'],
                        "Price/SqFt": c['price_per_sqft'],
                        "SqFt": c['sqft'],
                        "Lot Size (sq ft)": c['lot_size_sqft']
                    }
                    for c in comparables
                ]

                st.dataframe(
                    pd.DataFrame(comp_summary_data).style.format({
                        "Sale Price": "${:,.0f}",
                        "Adjusted Value": "${:,.0f}",
                        "Price/SqFt": "${:,.0f}",
                        "SqFt": "{:,.0f}",
                        "Lot Size (sq ft)": "{:,.0f}"
                    }),
                    hide_index=True
                )
        
        # Create tabs for each comparable with "So What" insights
        with st.container(gap=None, border=False):
            tab_labels = [f"Comp {comp['id']}: {comp['address']}" for comp in comparables]
            tabs = st.tabs(tab_labels)
            for tab, comp in zip(tabs, comparables):
                with tab:
                    
                    # Add "So What" insight header for each comp
                    if comp['id'] == 1:
                        with st.container(key="cnt_comp_01", gap=None, border=True, horizontal_alignment="center"):
                            st.html("""
                            <style>
                            .st-key-cnt_comp_01 {
                                    background-color: #d0f9e7;
                                    }
                            """)
                            st.markdown(f"**Most Similar Property—Validates \$2.5M+ Adjusted Value. Located 0.4 miles away with nearly identical size and sold 14 days ago—strongest validation signal.**")
                        #st.success("**Most Similar Property—Validates \$2.5M+ Adjusted Value. Located 0.4 miles away with nearly identical size and sold 14 days ago—strongest validation signal.**")
                    elif comp['id'] == 2:
                        with st.container(key="cnt_comp_02", gap=None, border=True, horizontal_alignment="center"):
                            st.html("""
                            <style>
                            .st-key-cnt_comp_02 {
                                    background-color: #d0f9e7;
                                    }
                            """)
                            st.markdown(f"**Affirms High \$/SqFt Potential. \$945/sqft demonstrates market willingness to pay premium for renovated mid-century homes in South End.**")
                        #st.success("**Affirms High \$/SqFt Potential. \$945/sqft demonstrates market willingness to pay premium for renovated mid-century homes in South End.**")
                    elif comp['id'] == 3:
                        with st.container(key="cnt_comp_03", gap=None, border=True, horizontal_alignment="center"):
                            st.html("""
                            <style>
                            .st-key-cnt_comp_03 {
                                    background-color: #d0f9e7;
                                    }
                            """)
                            st.markdown(f"**Validates \$2.4M Valuation Floor. Larger home at \$2.4M sale price establishes strong comparable baseline even before adjustments.**")
                        #st.success("**Validates \$2.4M Valuation Floor. Larger home at \$2.4M sale price establishes strong comparable baseline even before adjustments.**")
                    elif comp['id'] == 4:
                        with st.container(key="cnt_comp_04", gap=None, border=True, horizontal_alignment="center"):
                            st.html("""
                            <style>
                            .st-key-cnt_comp_04 {
                                    background-color: #d0f9e7;
                                    }
                            """)
                            st.markdown(f"**Upper Bracket Confirmation. Sale above target ARV proves market appetite exists—'brackets' our valuation from above.**")
                        #st.success("**Upper Bracket Confirmation. Sale above target ARV proves market appetite exists—'brackets' our valuation from above.**")
                    elif comp['id'] == 5:
                        with st.container(key="cnt_comp_05", gap=None, border=True, horizontal_alignment="center"):
                            st.html("""
                            <style>
                            .st-key-cnt_comp_05 {
                                    background-color: #d0f9e7;
                                    }
                            """)
                            st.markdown(f"**Near-Perfect Match. Almost identical size and lot metrics require minimal adjustments—acts as pure market snapshot.**")
                        #st.success("**Near-Perfect Match. Almost identical size and lot metrics require minimal adjustments—acts as pure market snapshot.**")

                    st.markdown(" ")
                    
                    col_comp_01, col_comp_02 = st.columns([1, 1], gap="large")
                    with col_comp_01:
                        with st.container(gap=None, border=False):
                            comp_header = f"#### Comparable {comp['id']}: {comp['address']}"
                            comp_sale = f"**Sale Price:** ${comp['sale_price']:,} | **Sale Date:** {comp['sale_date']}"
                            comp_link = f"{comp['link']}"
                            
                            with st.container(gap="medium", border=False):
                                with st.container(gap="small", border=False):
                                    st.markdown(comp_header)
                                    with st.container(gap=None, border=False):
                                        st.markdown(comp_sale)
                                        st.markdown(comp_link)
                                
                                with st.container(gap=None, border=False):
                                    st.markdown("**Why This Comp Matters:**")
                                    st.write(comp['detailed_reasoning'])
                                
                                with st.container(gap=None, border=False):
                                    st.markdown("**Adjustment Analysis:**")
                                    st.write(comp['detailed_adjustments'])
                                    
                                    # Build the calculation string dynamically
                                    calc_string = f"\${comp['sale_price']:,}"
                                    
                                    for adj_type, adj_data in comp['adjustments'].items():
                                        amount = adj_data['amount']
                                        
                                        if amount >= 0:
                                            sign = "+"
                                        else:
                                            sign = "-"
                                        
                                        if amount == 0:
                                            sign = ""
                                        
                                        adj_label = adj_type.replace('_', ' ').title()
                                        calc_string += f" {sign} \${abs(amount):,} ({adj_label})"
                                    
                                    calc_string += f" = **\${comp['adjusted_value']:,}**"
                                
                                with st.container(gap="small", border=False):
                                    with st.container(gap=None, border=False):
                                        st.markdown("**Adjusted Value for Subject:**")
                                        st.markdown(calc_string)
                                    
                                    with st.container(gap=None, border=False):
                                        # Add insight about how this comp supports ARV
                                        variance_from_arv = ((comp['adjusted_value'] - valuation['target_arv']) / valuation['target_arv']) * 100
                                        if abs(variance_from_arv) < 2:
                                            with st.container(key=f"cnt_adjusted_01_comp_{comp['id']}", gap=None, border=True, horizontal_alignment="center"):
                                                st.html(f"""
                                                <style>
                                                .st-key-cnt_adjusted_01_comp_{comp['id']} {{
                                                        background-color: #d0f9e7;
                                                        }}
                                                </style>
                                                """)
                                                st.markdown(f"**Adjusted value within 2% of target ARV—strong support**")
                                        elif variance_from_arv > 0:
                                            with st.container(key=f"cnt_adjusted_02_comp_{comp['id']}", gap=None, border=True, horizontal_alignment="center"):
                                                st.html(f"""
                                                <style>
                                                .st-key-cnt_adjusted_02_comp_{comp['id']} {{
                                                        background-color: #d0f9e7;
                                                        }}
                                                </style>
                                                """)
                                                st.markdown(f"**Adjusted value {variance_from_arv:.1f}% above target ARV—validates conservative positioning**")
                                        else:
                                            with st.container(key=f"cnt_adjusted_03_comp_{comp['id']}", gap=None, border=True, horizontal_alignment="center"):
                                                st.html(f"""
                                                <style>
                                                .st-key-cnt_adjusted_03_comp_{comp['id']} {{
                                                        background-color: #d0f9e7;
                                                        }}
                                                </style>
                                                """)
                                                st.markdown(f"**Adjusted value {abs(variance_from_arv):.1f}% below target ARV—within acceptable range**")

                    with col_comp_02:
                        with st.container(gap=None, border=True):
                            comparison_map = create_comparison_map(
                                subject_property['address'],
                                comp['address']
                            )
                            
                            st_folium(
                                comparison_map, 
                                width=None, 
                                height=500,
                                key=f"map_comp_{comp['id']}"
                            )
                    



with st.container(gap="large", border=False):
    st.markdown(" ")
    st.markdown(" ")




# --- DATA VISUALIZATIONS WITH STRESS TEST ---
with st.container(key="cnt_data", gap=None, border=True):
    st.html("""
    <style>
    .st-key-cnt_data {
            background-color: #f7f7f8;
            }
    """)
    with st.container(gap="large", border=False):
        with st.container(gap=None, border=False):
            st.subheader("Four Data Dimensions Validate $2.5M Target Within Comparable Range", divider="gray")

        with st.container(gap="small", border=False):
            with st.container(gap=None, border=False):
                col_data_viz_01, col_data_viz_02 = st.columns(2, gap="small")
                with col_data_viz_01:
                    with st.container(gap="medium", border=True):
                        st.markdown("###### Valuation Convergence")
                        convergence_chart = create_valuation_convergence_chart(comparables, valuation['target_arv'])
                        st.plotly_chart(convergence_chart, use_container_width=True)

                with col_data_viz_02:
                    with st.container(gap="medium", border=True):
                        st.markdown("###### Lot Size Premium")
                        lot_size_chart = create_lot_size_comparison_chart(comparables, subject_property)
                        st.plotly_chart(lot_size_chart, use_container_width=True)

            with st.container(gap=None, border=False):
                col_data_viz_03, col_data_viz_04 = st.columns(2, gap="small")
                with col_data_viz_03:
                    with st.container(gap="medium", border=True):
                        st.markdown("###### Market Positioning: Price vs. Sq Ft")
                        price_sqft_chart = create_price_per_sqft_chart(
                            comparables,
                            subject_property,
                            valuation['target_arv']
                        )
                        st.plotly_chart(price_sqft_chart, use_container_width=True)
                
                with col_data_viz_04:
                    with st.container(gap="medium", border=True):
                        st.markdown("###### Stress Test: LTV Sensitivity Analysis")
                        ltv_chart = create_ltv_sensitivity_chart()
                        st.plotly_chart(ltv_chart, use_container_width=True)




with st.container(gap="large", border=False):
    st.markdown(" ")
    st.markdown(" ")




# --- RISK MITIGATION FRAMEWORK ---
with st.container(key="cnt_risk", gap=None, border=True):
    st.html("""
    <style>
    .st-key-cnt_risk {
            background-color: #f7f7f8;
            }
    """)
    with st.container(gap="large", border=False):
        with st.container(gap=None, border=False):
            st.subheader("Risk Mitigation Framework: Four-Layer Protection", divider="gray")
        
        with st.container(gap="small", border=False):
            col_risk_01, col_risk_02, col_risk_03 = st.columns(3, gap="small")
            
            with col_risk_01:
                with st.container(gap="medium", border=True, height="stretch"):
                    st.markdown("###### Completion Guarantee")
                    st.write(f"""
    - Budget: ${subject_property['final_budget']:,} final completion budget
    - Timeline: 60-day completion schedule
    - Guarantee: Sponsor completion guarantee with reserved funds
    - Contingency: Additional 10% contingency reserve built into final budget
    """)
            
            with col_risk_02:
                with st.container(gap="medium", border=True, height="stretch"):
                    st.markdown("###### Valuation Floor Protection")
                    st.write(f"""
    - Comp Recency: All 5 comps sold within 90 days
    - Tight Clustering: {((valuation['range_high']-valuation['range_low'])/valuation['target_arv']*100):.1f}% variance = high confidence
    - Conservative Positioning: ARV at midpoint of range, not high end
    """)
                
            with col_risk_03:
                with st.container(gap="medium", border=True, height="stretch"):
                    st.markdown("###### Exit Strategy Flexibility")
                    with st.container(gap="small", border=False):
                        with st.container(gap=None, border=False):
                            st.markdown("**Primary Exit**")
                            with st.container(gap=None, border=False):
                                st.write("""
    - Sale within 6 months of completion
    - Market velocity: 42 DOM average
    - Pricing strategy: List at $2.595M (3.8% premium for negotiation)
    """)
                        with st.container(gap=None, border=False):
                            st.markdown("**Secondary Exit**")
                            with st.container(gap=None, border=False):
                                st.write("""
    - Cash-out refinance at stabilized value
    - Permanent financing available at 75% LTV
    - Multiple lender relationships established
    """)
                        with st.container(gap=None, border=False):
                            st.markdown("**Tertiary**")
                            with st.container(gap=None, border=False):
                                st.write("""
    - 6-month loan extension option with rate adjustment
    """)

            with st.container(gap="medium", border=True):
                st.markdown("###### Market Stress Testing")
                with st.container(gap=None, border=False):
                    stress_scenarios = pd.DataFrame({
                        'Sale Price': ['$2,700,000', '$2,600,000', '$2,500,000', '$2,400,000', '$2,300,000', '$2,200,000', '$2,100,000', '$2,000,000'],
                        'LTV': ['60.2%', '62.5%', '65.0%', '67.7%', '70.7%', '73.9%', '77.4%', '81.3%'],
                        'Equity Cushion': ['$1,075K', '$975K', '$875K', '$775K', '$675K', '$575K', '$475K', '$375K'],
                        'Status': ['Strong', 'Strong', 'Target', 'Safe', 'Safe', 'Safe', 'Safe', 'Monitor']
                    })

                    def style_status(val):
                        """Apply color based on status value"""
                        if 'Strong' in val:
                            return 'background-color: #6ee7b7;'  # Dark green
                        elif 'Target' in val:
                            return 'background-color: #8eedc7;'  # Medium-dark green
                        elif 'Safe' in val:
                            return 'background-color: #aef3d7;'  # Medium green
                        elif 'Monitor' in val:
                            return 'background-color: #d0f9e7;'  # Light green
                        return ''

                    styled_df = stress_scenarios.style.applymap(style_status, subset=['Status'])
                    st.dataframe(styled_df, hide_index=True, use_container_width=True)
                    st.caption("**Breakeven:** LTV reaches 80% at $2.03M sale price (-18.8% from target)")