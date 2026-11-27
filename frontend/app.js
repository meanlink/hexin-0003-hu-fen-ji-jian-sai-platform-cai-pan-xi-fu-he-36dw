import {boutsPage} from "./pages/bouts.js";
import {callsPage} from "./pages/calls.js";
import {calibrationPage} from "./pages/calibration.js";
import {reviewsPage} from "./pages/reviews.js";

export default {
  title: "弧分 · 击剑赛台裁判席复核",
  subtitle: "经纬市击剑协会 / 重剑值班台",
  pages: [
    {id: "bouts", title: "对阵计分簿", render: boutsPage},
    {id: "calls", title: "原判并排", render: callsPage},
    {id: "calibration", title: "席位校准", render: calibrationPage},
    {id: "reviews", title: "复判交接", render: reviewsPage},
  ],
};
