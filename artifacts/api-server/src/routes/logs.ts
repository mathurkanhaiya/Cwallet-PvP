import { Router, type IRouter } from "express";
import { db } from "@workspace/db";
import { sql } from "drizzle-orm";

const router: IRouter = Router();

router.get("/logs", async (req, res) => {
  try {
    const limit = parseInt((req.query.limit as string) || "50");
    const result = await db.execute(
      sql`SELECT * FROM admin_logs ORDER BY created_at DESC LIMIT ${limit}`
    );
    res.json({ logs: result.rows });
  } catch (err) {
    req.log.error({ err }, "Error getting logs");
    res.status(500).json({ error: "Internal server error" });
  }
});

export default router;
