import { chromium } from "@playwright/test";
const B="http://localhost:3000";
const b = await chromium.launch(); const p = await b.newPage();
const errs = []; p.on("pageerror", e => errs.push("PAGEERROR " + (e.stack||e.message).slice(0, 900)));
await p.goto(B+"/login",{timeout:120000}); await p.fill("#email","owner@demo.aiops-demo.com"); await p.fill("#password","Demo@2026!"); await p.click("button[type=submit]"); await p.waitForURL("**/dashboard",{timeout:120000});
await p.goto(B+"/copilot",{timeout:120000}); await p.fill("#q","What was our revenue in the last 30 days?"); await p.getByRole("button",{name:/^ask$/i}).click();
await p.waitForTimeout(25000); console.log(errs.join("\n---\n")); await b.close();
