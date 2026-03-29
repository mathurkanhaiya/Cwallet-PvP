import { Router, type IRouter } from "express";
import { db } from "@workspace/db";
import { sql } from "drizzle-orm";

const router: IRouter = Router();

// List bets with optional status filter
router.get("/bets", async (req, res) => {
  try {
    const status = req.query.status as string | undefined;
    const limit = parseInt((req.query.limit as string) || "50");
    const offset = parseInt((req.query.offset as string) || "0");

    let query = `SELECT * FROM bets`;
    const params: unknown[] = [];

    if (status) {
      query += ` WHERE status = $1`;
      params.push(status);
      query += ` ORDER BY created_at DESC LIMIT $${params.length + 1} OFFSET $${params.length + 2}`;
    } else {
      query += ` ORDER BY created_at DESC LIMIT $1 OFFSET $2`;
    }

    params.push(limit, offset);

    const result = await db.execute(sql.raw(query.replace(/\$(\d+)/g, (_, i) => `$${i}`)));

    // Count total
    let countQuery = `SELECT COUNT(*) as count FROM bets`;
    if (status) countQuery += ` WHERE status = '${status.replace(/'/g, "''")}'`;
    const countResult = await db.execute(sql.raw(countQuery));
    const total = parseInt((countResult.rows[0] as Record<string, unknown>)?.count as string || "0");

    res.json({ bets: result.rows, total });
  } catch (err) {
    req.log.error({ err }, "Error listing bets");
    res.status(500).json({ error: "Internal server error" });
  }
});

// Get single bet
router.get("/bets/:betId", async (req, res) => {
  try {
    const { betId } = req.params;
    const result = await db.execute(
      sql`SELECT * FROM bets WHERE bet_id = ${betId}`
    );
    if (!result.rows.length) {
      return res.status(404).json({ error: "Bet not found" });
    }
    res.json(result.rows[0]);
  } catch (err) {
    req.log.error({ err }, "Error getting bet");
    res.status(500).json({ error: "Internal server error" });
  }
});

// Cancel a bet (admin)
router.delete("/bets/:betId", async (req, res) => {
  try {
    const { betId } = req.params;
    await db.execute(
      sql`UPDATE bets SET status = 'cancelled' WHERE bet_id = ${betId}`
    );
    await db.execute(
      sql`INSERT INTO admin_logs (admin_id, action, details) VALUES (2139807311, 'cancel_bet', ${betId})`
    );
    res.json({ success: true, message: `Bet ${betId} cancelled` });
  } catch (err) {
    req.log.error({ err }, "Error cancelling bet");
    res.status(500).json({ error: "Internal server error" });
  }
});

// Force win (admin)
router.post("/bets/:betId/forcewin", async (req, res) => {
  try {
    const { betId } = req.params;
    const { side } = req.body as { side: string };
    await db.execute(
      sql`UPDATE bets SET status = 'completed' WHERE bet_id = ${betId}`
    );
    await db.execute(
      sql`INSERT INTO admin_logs (admin_id, action, details) VALUES (2139807311, 'forcewin', ${`bet=${betId} side=${side}`})`
    );
    res.json({ success: true, message: `Bet ${betId} force-won by ${side}` });
  } catch (err) {
    req.log.error({ err }, "Error force-winning bet");
    res.status(500).json({ error: "Internal server error" });
  }
});

export default router;
