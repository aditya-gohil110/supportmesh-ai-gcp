import streamlit as st
import requests
import time
from ledger import write_to_ledger

TRIAGE_URL = "https://supportmesh-triage-70006858305.us-central1.run.app"

if "last_ticket_id" not in st.session_state:
    st.session_state.last_ticket_id = ""

st.set_page_config(page_title="SupportMesh", page_icon="✈️", layout="wide")
st.title("✈️ SupportMesh")
st.caption("AI-Powered Airline Customer Support Intelligence")

tab1, tab2 = st.tabs(["Submit Ticket", "Review Queue"])

with tab1:
    st.subheader("New Customer Ticket")
    ticket_id = st.text_input("Ticket ID", value=f"TKT-{int(time.time())}")
    message = st.text_area("Customer Message", height=120,
        placeholder="e.g. my flight was cancelled and I want a refund")

    if st.button("Analyze & Submit", type="primary", use_container_width=True):
        if not message.strip():
            st.warning("Please enter a customer message.")
        else:
            with st.spinner("Sending to Triage Node..."):
                response = requests.post(f"{TRIAGE_URL}/classify",
                    json={"message": message, "ticket_id": ticket_id})
                data = response.json()

            st.session_state.last_ticket_id = ticket_id
            st.success(f"Ticket {ticket_id} submitted — copy this ID to review in the Review Queue tab.")

            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Intent", data["intent"].replace("_", " ").title())
            with col2:
                st.metric("Sentiment", data["sentiment"].title())
            with col3:
                priority = data["priority"]
                color = "🔴" if priority == "HIGH" else "🟡" if priority == "MEDIUM" else "🟢"
                st.metric("Priority", f"{color} {priority}")

            confidence = data["confidence"]
            st.progress(confidence, text=f"Confidence: {int(confidence*100)}%")

            if confidence < 0.90:
                st.warning("⚠️ Low confidence — flagged for human review.")
            else:
                st.success("✅ High confidence — processing automatically.")

            with st.spinner("Waiting for Knowledge & Resolution nodes..."):
                for i in range(12):
                    time.sleep(5)
                    result = requests.get(f"{TRIAGE_URL}/result/{ticket_id}").json()
                    if result.get("status") == "complete":
                        break

            if result.get("status") == "complete":
                st.divider()
                st.subheader("💬 Draft Response")
                st.info(result.get("draft_response", ""))

                with st.expander("📄 Retrieved Policy Documents"):
                    for doc in result.get("retrieved_docs", []):
                        st.write(f"• {doc}")

                with st.expander("🔍 Reasoning"):
                    st.write(result.get("reasoning", ""))

                if confidence >= 0.90:
                    with st.spinner("Writing to Azure Confidential Ledger..."):
                        txn = write_to_ledger({
                            "action": "auto_approved",
                            "ticket_id": ticket_id,
                            "intent": data["intent"],
                            "confidence": confidence,
                            "decision": "auto_processed"
                        })
                    if txn:
                        st.caption(f"🔐 Azure Ledger transaction: {txn}")
            else:
                st.warning("Still processing — paste the ticket ID into Review Queue to check later.")

with tab2:
    st.subheader("Human Review Queue")
    st.caption("Enter a ticket ID to review and approve or reject the AI draft response.")

    default_id = st.session_state.last_ticket_id
    ticket_id_input = st.text_input("Ticket ID to review", value=default_id)

    if ticket_id_input:
        result = requests.get(f"{TRIAGE_URL}/result/{ticket_id_input}").json()

        if result.get("status") == "not_found":
            st.error("Ticket not found.")
        elif result.get("status") == "processing":
            st.warning("Still processing — wait a moment and re-enter the ticket ID.")
        else:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Intent", result.get("intent", "").replace("_", " ").title())
            with col2:
                st.metric("Sentiment", result.get("sentiment", "").title())
            with col3:
                priority = result.get("priority", "")
                color = "🔴" if priority == "HIGH" else "🟡" if priority == "MEDIUM" else "🟢"
                st.metric("Priority", f"{color} {priority}")

            confidence = result.get("confidence", 0)
            st.progress(confidence, text=f"Confidence: {int(confidence*100)}%")

            if confidence < 0.90:
                st.error("⚠️ Low confidence — human review required before sending.")
            else:
                st.success("✅ High confidence classification.")

            st.subheader("Customer Message")
            st.write(result.get("message", ""))

            st.subheader("💬 Draft Response")
            draft = result.get("draft_response", "Still processing...")
            edited_response = st.text_area("Edit if needed:", value=draft, height=150)

            with st.expander("📄 Retrieved Policy Documents"):
                for doc in result.get("retrieved_docs", []):
                    st.write(f"• {doc}")

            st.divider()
            col_a, col_b, col_c = st.columns(3)

            with col_a:
                if st.button("✅ Approve & Send", type="primary", use_container_width=True):
                    with st.spinner("Writing to Azure Confidential Ledger..."):
                        txn = write_to_ledger({
                            "action": "human_approved",
                            "ticket_id": ticket_id_input,
                            "intent": result.get("intent"),
                            "confidence": confidence,
                            "decision": "approved",
                            "agent": "human_reviewer"
                        })
                    st.success("✅ Response approved and sent!")
                    if txn:
                        st.caption(f"🔐 Azure Ledger transaction: {txn}")
                    st.balloons()

            with col_b:
                if st.button("✏️ Edit & Send", use_container_width=True):
                    with st.spinner("Writing to Azure Confidential Ledger..."):
                        txn = write_to_ledger({
                            "action": "human_edited",
                            "ticket_id": ticket_id_input,
                            "intent": result.get("intent"),
                            "confidence": confidence,
                            "decision": "edited_and_sent",
                            "response_sent": edited_response,
                            "agent": "human_reviewer"
                        })
                    st.success("✏️ Edited response sent!")
                    if txn:
                        st.caption(f"🔐 Azure Ledger transaction: {txn}")

            with col_c:
                if st.button("❌ Reject & Escalate", use_container_width=True):
                    with st.spinner("Writing to Azure Confidential Ledger..."):
                        txn = write_to_ledger({
                            "action": "human_rejected",
                            "ticket_id": ticket_id_input,
                            "intent": result.get("intent"),
                            "confidence": confidence,
                            "decision": "rejected_escalated",
                            "agent": "human_reviewer"
                        })
                    st.error("❌ Ticket escalated to senior agent.")
                    if txn:
                        st.caption(f"🔐 Azure Ledger transaction: {txn}")
