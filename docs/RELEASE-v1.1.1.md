# ClinicalPulse v1.1.1

This patch fixes a Windows restart failure found after the v1.1.0 publication. A startup with an existing owner-only password file now recognizes that its ACL already meets policy. A changed ACL is applied through the file access-rule API.

Regression verification covers two consecutive ACL applications and Windows shutdown and relaunch with the same database. This patch retains the v1.1.0 connector verification and security improvements.
