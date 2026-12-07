# Demonstration

1. Start ClinicalPulse, sign in, and open **Simulation**. Start the **normal** scenario with seed 42.
2. Visit **Overview** and observe the transaction count update over SSE. Check the **Synthetic** data source filter.
3. Choose **outage** and start it. Confirm the synthetic interface becomes unavailable and failed delivery events appear.
4. Open **Alerts**, acknowledge the availability alert, and choose **Create incident**.
5. In **Failed transactions**, inspect a failed event and open **Trace**. Optionally mark it reviewed and request a synthetic retry.
6. Start **recovery** in Simulation. Confirm the alert history records recovery. The synthetic retry worker can finish when the bus is healthy.
7. Open the incident, enter a timeline note and choose **Resolved** with a summary and root cause. Export the performance report to CSV.
8. Stop the simulation. Enable any authorized local connector independently to show observed application health.

The demo availability rule has a 30-second cooldown after recovery. Use a fresh runtime for repeatable first-run acceptance tests.
