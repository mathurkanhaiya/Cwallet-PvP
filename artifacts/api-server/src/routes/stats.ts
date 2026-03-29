import { Router, type IRouter } from "express";
import { db } from "@workspace/db";
import { sql } from "drizzle-orm";

const router: IRouter = Router();

router.get("/stats", async (req, res) => {
  try {
    const result = await db.execute(sql`
      SELECT
        COUNT(*)::int as total_bets,
        COUNT(*) FILTER (WHERE status = 'completed')::int as completed_bets,
        COUNT(*) FILTER (WHERE status IN ('pending', 'awaiting_payment', 'awaiting_acceptance'))::int as pending_bets,
        COUNT(*) FILTER (WHERE status = 'cancelled')::int as cancelled_bets,
        COALESCE(SUM(amount) FILTER (WHERE status = 'completed'), 0)::text as total_volume,
        COALESCE(SUM(house_fee) FILTER (WHERE status = 'completed'), 0)::text as total_fees
      FROM bets
    `);
    res.json(result.rows[0] || {
      total_bets: 0,
      completed_bets: 0,
      pending_bets: 0,
      cancelled_bets: 0,
      total_volume: "0",
      total_fees: "0"
    });
  } catch (err) {
    req.log.error({ err }, "Error getting stats");
    res.status(500).json({ error: "Internal server error" });
  }
});

export default router;
