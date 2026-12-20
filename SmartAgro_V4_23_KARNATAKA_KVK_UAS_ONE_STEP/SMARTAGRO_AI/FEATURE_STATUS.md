# Feature status — SmartAgro AI V4.21

| Feature | Current status | Important boundary |
|---|---|---|
| Registration and login | Implemented | Production security review still needed |
| Farm records | Implemented | SQLite persistence; configure a persistent Render disk |
| Crop recommendation | Implemented | Transparent agronomic screening, not a probability or guarantee |
| Crop comparison and what-if | Implemented | Scenario results depend on entered assumptions |
| Crop health journal | Implemented | Farmer-entered observations |
| Weather and climate | Provider-dependent | Open-Meteo current conditions and short forecast; not a seasonal climate prediction |
| Smart irrigation | Indicative estimate | Depends on crop-water range, rainfall, area and method assumptions; not field-calibrated |
| Fertilizer advisor | Screening only | Does not prescribe a dose without soil test and local guidance |
| Seed selection | Planning guidance | Verified district-level released-variety catalogue is not bundled |
| Crop rotation | Planning guidance | Check local agronomic suitability and disease history |
| Intercropping | Planning guidance | Row ratios and spacing require local package-of-practices confirmation |
| Pest risk | Screening only | Generic weather/field risk indicators; not a confirmed outbreak warning |
| Weed detection | Upload workflow | Validated model weights are not bundled |
| AI Crop Doctor | Conditional | Groq vision service required; image-based diagnosis is preliminary |
| AI Farming Assistant | Conditional | Groq API key and network required; never treats missing data as known |
| Market prices | Provider-dependent | Requires valid data.gov.in access and commodity/market matching |
| Government schemes | Information directory | Eligibility and application must be confirmed on official portals |
| Satellite land mapping | Implemented | User-drawn polygon and area calculation; not cadastral survey |
| Groundwater information | Screening information | Not a measured aquifer or borewell-yield model |
| Community hub | Basic | Moderation controls are limited |
| Reports | Basic PDF summary | Verify report contents before official use |
| PWA | Basic | Browser/device installation and offline behavior need real-device testing |

## Retired in V4.21

Yield Prediction, Profit Calculator, District Crop History, Crop Growing Locations, Storage Management, Harvest Planner, Farm Calendar, Digital Twin and Crop Photo Library are removed from the user interface and standalone backend workspaces. Existing farmer records are not deleted. Crop photographs used within recommendation cards remain supported.
