import { Router, type IRouter } from "express";
import healthRouter from "./health";
import betsRouter from "./bets";
import statsRouter from "./stats";
import settingsRouter from "./settings";
import logsRouter from "./logs";

const router: IRouter = Router();

router.use(healthRouter);
router.use(betsRouter);
router.use(statsRouter);
router.use(settingsRouter);
router.use(logsRouter);

export default router;
