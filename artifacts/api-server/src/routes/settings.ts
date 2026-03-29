import { Router, type IRouter } from "express";
import { db } from "@workspace/db";
import { sql } from "drizzle-orm";

const router: IRouter = Router();

router.get("/settings", async (req, res) => {
  try {
    const result = await db.execute(sql`SELECT * FROM settings ORDER BY key`);
    res.json({ settings: result.rows });
  } catch (err) {
    req.log.error({ err }, "Error getting settings");
    res.status(500).json({ error: "Internal server error" });
  }
});

router.put("/settings/:key", async (req, res) => {
  try {
    const { key } = req.params;
    const { value } = req.body as { value: string };
    await db.execute(sql`
      INSERT INTO settings (key, value, updated_at) VALUES (${key}, ${value}, NOW())
      ON CONFLICT (key) DO UPDATE SET value = ${value}, updated_at = NOW()
    `);
    await db.execute(sql`
      INSERT INTO admin_logs (admin_id, action, details) VALUES (2139807311, 'update_setting', ${`${key}=${value}`})
    `);
    res.json({ success: true, message: `Setting ${key} updated` });
  } catch (err) {
    req.log.error({ err }, "Error updating setting");
    res.status(500).json({ error: "Internal server error" });
  }
});

export default router;
