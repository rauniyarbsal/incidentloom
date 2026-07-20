# Exact manual deployment order

1. Resolve hydration warning.
2. Run all local release checks.
3. Initialize local Git repository.
4. Review staged files and secret scan.
5. Create private GitHub repository.
6. Push main branch.
7. Provision managed PostgreSQL.
8. Provision managed Redis.
9. Provision Qdrant.
10. Configure and deploy API.
11. Run one-shot migrations.
12. Configure and deploy worker.
13. Provision canonical demo workspace.
14. Configure scheduled daily reset.
15. Verify API and worker.
16. Import frontend into Vercel using frontend root directory.
17. Configure final frontend URL in backend CORS/cookie settings.
18. Configure backend API URL in Vercel.
19. Redeploy where required.
20. Run full public-demo verification.
21. Capture screenshots and demo video.
22. Make GitHub repository public only after final secret/security review, if desired.

The first two steps are complete only when the clean-browser hydration diagnosis and `make test`, `make lint`, `make typecheck`, `make build-prod`, `make smoke-prod`, `make demo-verify`, and `make deploy-check` pass. Steps 3 onward are intentionally manual.
