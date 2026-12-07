# Metrics reference

- Transaction volume counts normalized event rows in the event-time window. A multi-stage correlation may contribute multiple rows.
- Success and error rates divide successful or failed rows by completed rows, respectively. Pending rows are separate. Zero completed rows yield a missing rate.
- Throughput is retained events divided by the window length in minutes. Queue trends show pending event observations per bucket.
- Median, p95 and p99 use linear interpolation of non-null duration measurements. p99 requires 100 observations. Trend bins show mean duration.
- Interface availability divides healthy checks by all observed checks in the window. Degraded and unavailable observations remain in the denominator. Zero checks yield missing availability. This is sample-weighted availability.
- The interface, alert and incident cards show current state. The data source filter applies to transaction and interface observations. Alerts and incidents are global.
- Incident resolution time is elapsed time from creation to resolution. Detection time requires persisted onset and detection timestamps. The synthetic availability rule currently supplies observed onset. Means require at least two observations.
- An SSE message contains a durable revision ID. The client reloads current records on connection and when the latest revision changes, so reconnect converges without replaying UI deltas.
