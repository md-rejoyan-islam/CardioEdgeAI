# Comparative Market Analysis of Portable and Wearable ECG Devices (`CardioEdgeAI` Positioning)

*A formal comparative technical assessment evaluating commercial portable and wearable ECG devices across cost, subscription policies, lead architecture, detectable arrhythmias, and technical constraints against the **CardioEdgeAI** prototype system.*

---

## 1. Commercial Portable and Wearable ECG Devices (Ordered Low-to-High by Price)

> *For baseline reference, the complete **`CardioEdgeAI` (`ESP32-S3 + AD8232`)** prototype incurs a core hardware cost of **~`BDT 2,500 – 3,200`** with **zero subscription fees**. Note: `CardioEdgeAI` is a **research prototype** and is **not FDA/CE cleared** for clinical diagnosis.*

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">Device Name &amp; Category</th>
      <th style="text-align: left;">Price &amp; Subscription (Low → High)</th>
      <th style="text-align: left;">Leads &amp; Acquisition</th>
      <th style="text-align: left;">Detectable Arrhythmias</th>
      <th style="text-align: left;">Key Limitations &amp; Comparative Standing</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>01</strong></td>
      <td style="text-align: left;"><strong>Contec PM10 Pocket ECG</strong><br><em>(Handheld Monitor)</em></td>
      <td style="text-align: left;"><code>BDT 6,000 – 10,000</code></td>
      <td style="text-align: left;"><code>1-Lead</code><br>(Handheld / lead cable)</td>
      <td style="text-align: left;">Basic heart rate and limited rhythm storage</td>
      <td style="text-align: left;">Lacks on-board deep learning (<code>TinyML</code>) beat classification and modern browser-based live diagnostic dashboards.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>02</strong></td>
      <td style="text-align: left;"><strong>Wellue DuoEK</strong><br><em>(Handheld / Chest Strap)</em></td>
      <td style="text-align: left;"><code>$60 – $100</code><br>(~<code>BDT 7,500 – 12,500</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code><br>(30 s – 5 min contact)</td>
      <td style="text-align: left;"><code>Sinus</code>, <code>AFib/AFL</code>, basic rate screening</td>
      <td style="text-align: left;">Consumer wellness grade (non-diagnostic in many regions); no open-source beat-level <code>TinyML</code> or local web server.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>03</strong></td>
      <td style="text-align: left;"><strong>Teton myECGai (Basic / Plus)</strong><br><em>[Bangladesh — BUET Collaboration]</em></td>
      <td style="text-align: left;"><code>BDT 7,999 – 9,999</code></td>
      <td style="text-align: left;"><code>1-Lead</code> (Basic) / <code>6-Lead</code> (Plus)</td>
      <td style="text-align: left;">9 to 13 rhythm irregularities (via Teton Health app)</td>
      <td style="text-align: left;">Primarily relies on a proprietary Android application; closed-source firmware; no custom on-device <code>TinyML</code> architecture or standalone local web server.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>04</strong></td>
      <td style="text-align: left;"><strong>Emay EMG-20 / 6L Portable ECG</strong><br><em>(Standalone Screen Monitor)</em></td>
      <td style="text-align: left;"><code>$79 – $169</code><br>(~<code>BDT 9,500 – 20,000</code>, no fee)</td>
      <td style="text-align: left;"><code>1-Lead</code> (EMG-20) / <code>6-Lead</code> (6L)<br>(30 s handheld)</td>
      <td style="text-align: left;">Basic rate, <code>AFib</code> &amp; rhythm trends (FDA-cleared 1L)</td>
      <td style="text-align: left;">No recurring fee, but requires staying still during 30 s capture; lacks open 7-class beat-level <code>TinyML</code> and multi-model benchmarking.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>05</strong></td>
      <td style="text-align: left;"><strong>AliveCor KardiaMobile</strong><br><em>(1-Lead and 6-Lead)</em></td>
      <td style="text-align: left;"><code>$79</code> (1L) / <code>$99–$149</code> (6L) (~<code>BDT 10,000–18,000</code>) + KardiaCare <code>$9.99/mo</code></td>
      <td style="text-align: left;"><code>1-Lead / 6-Lead</code><br>(30 s finger/leg contact)</td>
      <td style="text-align: left;"><strong>Free:</strong> <code>AFib</code>, Bradycardia, Tachycardia, Normal<br><strong>Paid:</strong> <code>PVC</code>, <code>SVE</code>, Wide QRS</td>
      <td style="text-align: left;">Requires a recurring monthly subscription (<code>$99/yr</code>) to unlock advanced arrhythmia detections such as <code>PVC</code> and <code>SVE</code>; closed-source and non-customizable.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>06</strong></td>
      <td style="text-align: left;"><strong>Samsung Galaxy Watch (Watch 4–7 / Ultra)</strong></td>
      <td style="text-align: left;"><code>$280 – $650+</code><br>(~<code>BDT 35,000 – 80,000+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code><br>(30 s button contact)</td>
      <td style="text-align: left;"><code>Sinus Rhythm</code> and <code>AFib</code> screening only</td>
      <td style="text-align: left;">Mandates a paired <code>Samsung Galaxy</code> phone; lacks beat-level <code>PVC/PAC</code> classification and open raw-waveform research access.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>07</strong></td>
      <td style="text-align: left;"><strong>Teton myECGai Pro &amp; Clinical Portable Machines</strong></td>
      <td style="text-align: left;"><code>BDT 35,999 – 48,000+</code><br>(Pro MRP ~<code>BDT 59,999</code>)</td>
      <td style="text-align: left;"><code>12-Lead</code><br>(Clinical portable)</td>
      <td style="text-align: left;">Full 12-lead clinical ECG reporting</td>
      <td style="text-align: left;">Prohibitive price and larger physical footprint make it unsuitable for everyday patient wearability or low-cost edge research.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>08</strong></td>
      <td style="text-align: left;"><strong>Wellue Checkme Pro</strong><br><em>(Holter + SpO2 Monitor)</em></td>
      <td style="text-align: left;"><code>$300 – $470+</code><br>(~<code>BDT 36,000 – 56,000+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code> / Holter cable</td>
      <td style="text-align: left;">Holter ECG rhythm events + <code>SpO2</code></td>
      <td style="text-align: left;">High import cost in Bangladesh; closed proprietary firmware with no custom TinyML pipeline.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>09</strong></td>
      <td style="text-align: left;"><strong>Withings ScanWatch 2 / Nova</strong><br><em>(Hybrid Smartwatch, FDA-Cleared)</em></td>
      <td style="text-align: left;"><code>$349 – $599</code><br>(~<code>BDT 42,000 – 72,000+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code><br>(30 s bezel contact)</td>
      <td style="text-align: left;"><code>Sinus Rhythm</code> and <code>AFib</code> screening</td>
      <td style="text-align: left;">Expensive; focuses on AFib/HR rather than single-beat <code>PAC/PVC/LBBB/RBBB</code> classification; raw model/firmware closed.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>10</strong></td>
      <td style="text-align: left;"><strong>Fourth Frontier X2</strong><br><em>(Continuous ECG Chest Strap)</em></td>
      <td style="text-align: left;"><code>$350 – $400+</code><br>(~<code>BDT 42,000 – 50,000+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code> continuous chest strap</td>
      <td style="text-align: left;">Continuous cardiac strain, HRV &amp; rhythm trends</td>
      <td style="text-align: left;">Geared primarily toward endurance athletes rather than open multi-class clinical arrhythmia benchmarking; high import overhead.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>11</strong></td>
      <td style="text-align: left;"><strong>QardioCore</strong><br><em>(Wireless Continuous ECG Strap, FDA-Cleared)</em></td>
      <td style="text-align: left;"><code>$449 – $479</code><br>(~<code>BDT 54,000 – 60,000+</code>)</td>
      <td style="text-align: left;"><code>3-Lead</code> continuous patchless strap</td>
      <td style="text-align: left;">Continuous ambulatory Holter monitoring, HRV</td>
      <td style="text-align: left;">Very expensive, limited regional stock, and tied to QardioMD clinical cloud ecosystem.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>12</strong></td>
      <td style="text-align: left;"><strong>Apple Watch (Series / Ultra)</strong><br><em>(FDA-Cleared ECG App)</em></td>
      <td style="text-align: left;"><code>$399 – $799+</code><br>(~<code>BDT 50,000 – 100,000+</code>)</td>
      <td style="text-align: left;"><code>1-Lead</code><br>(30 s Digital Crown contact)</td>
      <td style="text-align: left;"><code>Sinus Rhythm</code> and <code>AFib</code> screening only</td>
      <td style="text-align: left;">High cost; requires an <code>iPhone</code> ecosystem; native app does not identify single-beat <code>PVC</code> or <code>PAC</code> (frequently reports <em>Inconclusive</em> or misclassifies as <em>AFib</em>).</td>
    </tr>
  </tbody>
</table>

---

## 2. Technical Advantages of the `CardioEdgeAI` Architecture

<table style="width: 100%; display: table; border-collapse: collapse;">
  <thead>
    <tr>
      <th style="text-align: center;">#</th>
      <th style="text-align: left;">Evaluation Criterion</th>
      <th style="text-align: left;">Limitations of Commercial Devices</th>
      <th style="text-align: left;"><code>CardioEdgeAI</code> Technical Advantage</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="text-align: center;"><strong>01</strong></td>
      <td style="text-align: left;"><strong>High Cost Efficiency</strong></td>
      <td style="text-align: left;"><code>KardiaMobile</code> (<code>BDT 10,000–18,000</code>), <code>myECGai</code> (<code>BDT 8,000–36,000</code>), and smartwatches (<code>BDT 35,000–100,000+</code>) are expensive for general users.</td>
      <td style="text-align: left;">A complete portable prototype using <code>ESP32-S3</code> and <code>AD8232</code> can be built for approximately <strong><code>BDT 2,500 – 3,200</code></strong>.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>02</strong></td>
      <td style="text-align: left;"><strong>Zero Monthly Subscription</strong></td>
      <td style="text-align: left;"><code>KardiaMobile</code> charges <code>$9.99/mo</code> (~<code>$99/yr</code>) under KardiaCare to unlock <code>PVC</code> and <code>SVE (PAC)</code> analysis.</td>
      <td style="text-align: left;">Single hardware build cost provides lifetime beat-level (<code>beat</code> / <code>beat7</code>), 4-class rhythm + Rate Engine, and pattern analysis with zero recurring fees.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>03</strong></td>
      <td style="text-align: left;"><strong>Beat-Level <code>PVC/PAC</code> &amp; Multi-Layer Detection</strong><br><em>(Resolving Smartwatch Blind Spots)</em></td>
      <td style="text-align: left;"><code>Apple Watch</code> and <code>Samsung Watch</code> fail to classify single-beat <code>PVC/PAC</code> events natively, returning <em>Inconclusive</em> or mislabeling as <em>AFib</em>.</td>
      <td style="text-align: left;">Combines <code>Beat AI</code> (Morphology + 4 RR features: <code>N, L, R, S, V, F, Q</code>), <code>4-Class Rhythm AI + Rate Engine</code>, and <code>Pattern Rules</code> (<code>VT, Bigeminy, Pause, SVT</code>) across three layers covering 16 categories.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>04</strong></td>
      <td style="text-align: left;"><strong>Pure On-Device <code>TinyML</code></strong><br><em>(Offline &amp; Private)</em></td>
      <td style="text-align: left;">Most commercial wearables offload AI processing to paired smartphone applications and cloud servers.</td>
      <td style="text-align: left;"><code>Full-INT8</code> quantized models (<code>~23.5 KB</code> Flash, <code>~13.2 KB</code> RAM) execute directly on the <code>ESP32-S3</code>, ensuring real-time inference without internet access and complete data privacy.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>05</strong></td>
      <td style="text-align: left;"><strong>Cross-Platform Live Web Dashboard</strong></td>
      <td style="text-align: left;"><code>Apple Watch</code> is locked to <code>iPhone</code>, <code>Samsung</code> to <code>Galaxy</code> handsets, and <code>myECGai</code> to dedicated <code>Android</code> apps.</td>
      <td style="text-align: left;"><code>ESP32-S3</code> hosts its own Wi-Fi SoftAP (<code>192.168.4.1</code>), while the local <code>website/</code> platform delivers real-time waveforms and printable reports in any standard browser.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>06</strong></td>
      <td style="text-align: left;"><strong>Regional 50 Hz Grid &amp; Noise Resilience</strong></td>
      <td style="text-align: left;">Foreign commercial hardware relies on fixed regional analog/digital filtering tuned to generic operating environments.</td>
      <td style="text-align: left;">Firmware incorporates a dedicated <code>50 Hz Notch Filter</code> for regional powerline interference alongside a <code>0.5–40 Hz</code> bandpass, Z-score normalization, and NSTDB noise-augmented training.</td>
    </tr>
    <tr>
      <td style="text-align: center;"><strong>07</strong></td>
      <td style="text-align: left;"><strong>Open &amp; Extensible Research Architecture</strong></td>
      <td style="text-align: left;">Commercial devices operate as closed black boxes; raw signals, filter coefficients, and model checkpoints cannot be inspected or tuned.</td>
      <td style="text-align: left;">Full open pipeline supporting 9 international databases, <code>float32 vs INT8</code> benchmarking (Macro-F1, Latency, Arena, Power), and modular expansion to additional arrhythmia categories.</td>
    </tr>
  </tbody>
</table>

---

## 3. Summary of Market Positioning

> **Comparative Conclusion:** Affordable consumer monitors on the market lack on-device AI beat classification, whereas commercial systems offering AI diagnostics remain cost-prohibitive or depend on ongoing monthly subscriptions. **CardioEdgeAI** bridges this gap through quantized `TinyML` and a three-layer wearable-and-web architecture—delivering low-cost, offline, subscription-free, real-time arrhythmia screening directly on microcontroller hardware and standard web browsers.
