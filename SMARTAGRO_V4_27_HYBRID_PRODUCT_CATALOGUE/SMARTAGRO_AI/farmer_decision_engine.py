"""Evidence-aware, farmer-readable decision support for SmartAgro.

Uses only farmer-entered records and weather/market observations supplied by the
application. It intentionally abstains from unsupported variety names, input
rates, local outbreak claims and guaranteed yield/profit estimates.
"""
from datetime import date

CROP_FAMILY = {
    'Rice':'cereal','Maize':'cereal','Wheat':'cereal','Ragi':'millet','Sorghum':'millet',
    'Pearl millet':'millet','Barley':'cereal','Pigeon pea':'legume','Chickpea':'legume',
    'Green gram':'legume','Black gram':'legume','Cowpea':'legume','Groundnut':'legume',
    'Lentil':'legume','Soybean':'legume','Tomato':'solanaceae','Chilli':'solanaceae',
    'Brinjal':'solanaceae','Potato':'solanaceae','Cotton':'fibre','Sugarcane':'industrial',
    'Onion':'allium','Garlic':'allium','Banana':'fruit'
}


def village_context(farm=None, soil=None):
    farm = farm or {}
    def get(k):
        try: return farm[k]
        except (KeyError, TypeError): return None
    place = ', '.join(str(x) for x in (get('village'), get('district'), get('state')) if x)
    missing = []
    for key, label in [('village','village'),('district','district'),('soil','soil type'),('water','water source/availability'),('current_crops','current crop and stage')]:
        if not get(key): missing.append(label)
    if not soil: missing.append('recent soil-test report')
    return {
        'farm_location': place or 'Not saved yet',
        'farm_area': f"{get('area')} {get('unit') or 'acre'}" if get('area') else 'Not recorded',
        'saved_soil_type': get('soil') or 'Not recorded',
        'irrigation_method': get('irrigation') or 'Not recorded',
        'previous_crops': get('previous_crops') or 'Not recorded',
        'current_crops': get('current_crops') or 'Not recorded',
        'information_to_add': missing or ['Farm profile is reasonably complete'],
        'why_it_matters': 'Village and field conditions help narrow advice, but a district name alone is not proof of local soil, rainfall, pest outbreak or variety suitability.'
    }


def soil_actions(soil_record=None, crop=None):
    if not soil_record:
        return {'status':'Soil test not available', 'what_to_do':['Collect a representative soil sample using the local agriculture department or laboratory sampling method.','Request pH, electrical conductivity (EC), organic carbon and available N, P and K; include micronutrients if the lab recommends them.','Keep the laboratory report and units. Do not apply a large fertilizer dose based only on leaf colour or a generic online chart.'], 'limit':'No nutrient deficiency or fertilizer dose can be diagnosed without measured values, units, crop and crop stage.'}
    def val(k):
        try:
            x=soil_record[k]
            return None if x in (None,'') else float(x)
        except (KeyError,TypeError,ValueError): return None
    ph,n,p,k = val('ph'),val('n'),val('p'),val('k')
    notes=[]
    if ph is None: notes.append('pH is missing; ask the laboratory for the pH result.')
    elif ph < 5.5: notes.append('The recorded pH is acidic. Ask the soil laboratory/KVK whether a crop-specific amendment is appropriate; do not calculate lime without soil test buffer requirement.')
    elif ph > 7.5: notes.append('The recorded pH is alkaline. Ask the laboratory/KVK to interpret nutrient availability and suitable management for this crop.')
    else: notes.append('The recorded pH is within a broad near-neutral screening band; crop-specific suitability still needs checking.')
    for key, value in [('N',n),('P',p),('K',k)]:
        notes.append(f'{key}: {value:g} recorded' if value is not None else f'{key}: not recorded')
    return {'status':'Soil report found — screening only','recorded_values':{'pH':ph,'N':n,'P':p,'K':k},'interpretation':notes,'what_to_do':['Confirm units, extraction method and test date on the report.','Match the report to this field and crop, then use the current state university/KVK recommendation.','Split fertilizer applications where the official crop package recommends it; avoid applying before heavy rain.'],'limit':'N-P-K values cannot be labelled low/adequate/high until units, lab method, soil type, crop and regional recommendation are known.'}


def seed_plan(crop, season, soil, water, district='', sowing_month='', duration='', seed_source='',
              taluk='', drainage='', previous_crop='', disease_history='', purpose='Grain yield',
              seed_class='Certified'):
    """Transparent field-fit screening; never invents a locally released variety."""
    c=(crop or '').strip().lower()
    s=(season or '').strip().lower()
    soil_l=(soil or '').strip().lower()
    w=(water or '').strip().lower()
    # Broad crop ecology checks; this is a screening score, not a variety-release claim.
    season_fit={
      'rice':{'kharif','rabi'},'paddy':{'kharif','rabi'},'maize':{'kharif','rabi'},
      'wheat':{'rabi'},'chickpea':{'rabi'},'gram':{'rabi'},'groundnut':{'kharif','rabi'},
      'sorghum':{'kharif','rabi'},'jowar':{'kharif','rabi'},'pearl millet':{'kharif'},
      'bajra':{'kharif'},'finger millet':{'kharif'},'ragi':{'kharif'},
      'green gram':{'kharif','rabi','summer'},'mung bean':{'kharif','rabi','summer'},
      'black gram':{'kharif','rabi'},'urad':{'kharif','rabi'},
      'tomato':{'kharif','rabi','zaid','summer'},'chilli':{'kharif','rabi'},
      'sugarcane':{'kharif','rabi','zaid'}
    }
    score=0; factors=[]
    allowed=season_fit.get(c)
    if allowed:
        if s in allowed: score+=35; factors.append({'factor':'Season fit','status':'Good fit','points':35,'detail':f'{crop} is commonly grown in the {season} season in suitable local conditions.'})
        else: factors.append({'factor':'Season fit','status':'Check local sowing window','points':0,'detail':f'The selected {season} season is not a common broad fit in this screening. Verify the current taluk advisory.'})
    else:
        score+=18; factors.append({'factor':'Season fit','status':'Needs local confirmation','points':18,'detail':'No crop-specific season rule is configured for this crop.'})
    soil_rules={
      'rice':('clay','loam','clayey'), 'groundnut':('sandy','red','sandy loam'),
      'maize':('loam','red','clay'), 'wheat':('loam','clay','black'),
      'chickpea':('black','loam','clay'), 'cotton':('black','clay'),
      'tomato':('loam','red','sandy loam'), 'chilli':('loam','red','black'),
      'ragi':('red','loam','sandy'), 'finger millet':('red','loam','sandy')
    }
    soil_good=soil_rules.get(c)
    if soil_good and any(x in soil_l for x in soil_good):
        score+=25; factors.append({'factor':'Soil fit','status':'Potentially suitable','points':25,'detail':f'{soil} can be compatible with {crop}, provided drainage and soil fertility are adequate.'})
    elif soil_good:
        factors.append({'factor':'Soil fit','status':'Needs checking','points':0,'detail':'Selected soil type is not in this broad crop-fit shortlist. Confirm with soil test and KVK.'})
    else:
        score+=12; factors.append({'factor':'Soil fit','status':'Not scored fully','points':12,'detail':'Crop-specific soil matching is not configured; seek local confirmation.'})
    water_rules={
      'rice':('assured','medium'),'paddy':('assured','medium'),
      'groundnut':('rainfed','low','medium'),'ragi':('rainfed','low','medium'),
      'finger millet':('rainfed','low','medium'),'maize':('medium','assured'),
      'tomato':('assured','medium'),'chilli':('assured','medium'),
      'cotton':('rainfed','medium','low'),'pearl millet':('rainfed','low')
    }
    required=water_rules.get(c)
    if required and w in required:
        score+=25; factors.append({'factor':'Water fit','status':'Potentially suitable','points':25,'detail':f'{water} water availability is broadly compatible with {crop}; confirm critical-stage water needs.'})
    elif required:
        factors.append({'factor':'Water fit','status':'Potential mismatch','points':0,'detail':f'{water} water may not match the broad needs of {crop}. Consider a shorter-duration or more drought-tolerant locally released option after KVK advice.'})
    else:
        score+=12; factors.append({'factor':'Water fit','status':'Needs local confirmation','points':12,'detail':'Water suitability needs crop- and variety-specific local guidance.'})
    d=(drainage or '').lower()
    if d in ('good','well drained','well-drained'):
        score+=15; factors.append({'factor':'Field drainage','status':'Good','points':15,'detail':'Good drainage reduces waterlogging risk for many crops.'})
    elif d in ('poor','waterlogging','waterlogged'):
        factors.append({'factor':'Field drainage','status':'Risk flag','points':0,'detail':'Poor drainage can reduce establishment and increase root disease risk. Improve drainage or select a locally suitable crop/variety.'})
    else:
        score+=7; factors.append({'factor':'Field drainage','status':'Not confirmed','points':7,'detail':'Inspect the field after rain before final seed choice.'})
    if previous_crop and previous_crop.strip().lower()==c:
        factors.append({'factor':'Previous crop','status':'Rotation warning','points':0,'detail':'Growing the same crop repeatedly can increase carry-over pest/disease and nutrient-balance risks. Confirm a suitable rotation locally.'})
    if disease_history:
        factors.append({'factor':'Past disease history','status':'Needs resistance cross-check','points':0,'detail':f'Previous field issue reported: {disease_history}. Ask KVK for varieties with documented resistance/tolerance; do not assume all varieties resist it.'})
    factors.append({'factor':'Sowing date and duration','status':'Needs local calendar check','points':0,'detail':f'Intended sowing month: {sowing_month or "not supplied"}; duration preference: {duration or "not supplied"}. Confirm the recommended sowing window and variety maturity for this taluk.'})
    score=min(100,score)
    checks=[
      'Ask the taluk KVK or State Agricultural University for a variety released/recommended for this exact agro-climatic zone and sowing window.',
      'Check the seed tag: crop, variety, seed class, lot number, germination, physical purity, test date, validity and producer details.',
      'Buy sealed seed from an authorised dealer/cooperative and keep the bill and tag; avoid loose or relabelled seed.',
      'Match maturity duration to the remaining season and dependable water. Do not choose a long-duration variety if late sowing or water shortage is likely.',
      'Check documented resistance/tolerance to the disease seen in your previous crop; do not infer resistance from the crop name alone.',
      'Follow the seed label and current local package for seed rate, spacing, seed treatment and sowing depth.'
    ]
    return {
      'field_fit_screening_score':score,
      'score_interpretation':'High screening fit' if score>=75 else ('Moderate screening fit — resolve flagged factors' if score>=50 else 'Low / uncertain fit — get local advice before buying'),
      'field_fit_factors':factors,
      'crop_and_conditions':{'crop':crop,'season':season,'soil':soil,'water':water,'drainage':drainage or 'Not supplied',
        'district':district or 'Not supplied','taluk':taluk or 'Not supplied','sowing_month':sowing_month or 'Not supplied',
        'preferred_duration':duration or 'Not supplied','previous_crop':previous_crop or 'Not supplied',
        'previous_disease':disease_history or 'Not supplied','purpose':purpose,'preferred_seed_class':seed_class},
      'variety_shortlist_status':'Exact variety names are not auto-selected without a verified current crop × taluk × season release/advisory match. This prevents unsupported or unsuitable variety suggestions.',
      'recommended_decision':'This system will not invent a variety name; confirm a locally released variety with the KVK.',
      'variety_selection_rules':[
        'First shortlist varieties officially released/recommended for the local agro-climatic zone.',
        'Then compare maturity duration, sowing window, water requirement and market/purpose.',
        'Compare disease resistance only where it is documented for that exact variety.',
        'Confirm current certified seed availability, lot quality and price with an authorised supplier.'
      ],
      'seed_purchase_checklist':checks,
      'before_sowing':['Check seedbed moisture and drainage after rain.','Check current district sowing advisory and short-range forecast.','Do a germination test when seed quality is uncertain.','Treat seed only with a crop- and seed-compatible registered product/biological formulation as locally advised.'],
      'information_needed':['Exact village and taluk','Sowing date or intended month','Reliable irrigation source','Previous crop and disease history','Purpose: grain, fodder, vegetable market or seed production'],
      'official_reference':{'Karnataka seed information and seed standards':'https://www.sujala3lri.karnataka.gov.in/MenuItem.aspx?type=seeds','ICAR KVK directory':'https://kvk.icar.gov.in/'},
      'farmer_tip':'Do not choose seed by advertisement or price alone. Match the locally released variety to sowing time, water, soil, duration, disease history and market purpose.'
    }

def rotation_plan(previous, proposed, previous_disease='', season='', water=''):
    pf,nf=CROP_FAMILY.get(previous),CROP_FAMILY.get(proposed)
    if previous.casefold()==proposed.casefold():
        verdict='Same crop repeated. A break crop may reduce repeated crop-specific pest and disease pressure where a locally suitable alternative exists.'
        rating='Needs careful review'
    elif pf and nf and pf==nf:
        verdict=f'Both crops are in the broad {pf} group. This may not provide a strong host-break for pests and diseases affecting that crop family.'
        rating='Limited rotation break'
    elif pf and nf:
        verdict=f'The crop groups differ ({pf} → {nf}). This may provide a useful break for some host-specific pests and diseases, but does not guarantee soil or yield benefits.'
        rating='Potential rotation break'
    else:
        verdict='Crop-family relationship is not confirmed in this guide. Ask the local KVK before finalising the sequence.'
        rating='Local confirmation needed'
    actions=['Check the next crop sowing window, rainfall outlook and field drainage.','Review previous crop disease and nematode history; avoid a host crop where the same serious soil-borne problem is present.','Use a locally recommended variety and follow its crop-specific nutrient and spacing package.','Manage diseased residues safely and avoid moving infested soil or planting material between fields.','Record establishment, pest incidence and input use to compare this rotation with the previous season.']
    if nf=='legume': actions.insert(1,'A healthy, well-nodulated pulse may contribute nitrogen to the system; benefit depends on nodulation, biomass, residue handling and following-crop management.')
    if previous_disease: actions.insert(0,'Previous disease recorded: '+previous_disease+'. Confirm host range and survival in soil/residues with a KVK before choosing the next crop.')
    return {'rotation_assessment':verdict,'screening_status':rating,'crop_groups':{'previous':pf or 'Not classified','next':nf or 'Not classified'},'field_action_plan':actions,'what_to_check_before_sowing':['Season and expected rainfall','Irrigation availability','Soil test and nutrient plan','Disease/pest history','Local market and labour availability'],'important_limit':'This is crop-family screening, not a district-validated rotation calendar or a promise of yield increase.'}


def intercropping_plan(main, intercrop, area_acre, district='', season='', water=''):
    pairs={('Maize','Pigeon pea'):'Cereal–pulse combination used in some production systems; local row ratio and variety duration must be confirmed.',('Maize','Green gram'):'Possible short-duration pulse option where sowing time and canopy development fit.',('Groundnut','Pigeon pea'):'Pulse combination used in some regions; spacing and duration are highly location-specific.',('Sugarcane','Green gram'):'May be considered only in the early, open-canopy stage where local guidance supports it.'}
    known=pairs.get((main,intercrop))
    return {'crop_pair':f'{main} + {intercrop}','field_area_acres':area_acre,'district':district or 'Not supplied','season':season or 'Not supplied','water_availability':water or 'Not supplied',
      'compatibility_screen':known or 'No verified compatibility record for this exact pair in this guide. Do not plant the whole field based on this screen.',
      'step_by_step_plan':['Ask the KVK/SAU for the locally tested row ratio, border arrangement, spacing and sowing dates.','Check whether both crops have compatible water demand, root depth, maturity period and shade tolerance.','Calculate seed separately for each crop using the locally recommended seed rate and actual row arrangement.','Start with a small trial strip and keep a comparable sole-crop strip.','Apply nutrients and plant protection according to each crop need and registered label; avoid assuming one crop treatment suits both.','Harvest and record each crop separately, including labour, irrigation and input costs.'],
      'avoid':['Do not use a generic row ratio from another district.','Do not intercrop two crops with strongly competing water needs in a water-limited field without local evidence.','Do not assume total yield or profit will automatically increase.'],
      'measure_success':['Plant population of each crop','Weed and pest pressure','Water use and labour','Marketable produce from each crop','Total output compared with sole-crop strip']}


def climate_field_actions(weather):
    if not weather: return {'status':'Weather unavailable','actions':['Enter the farm village or use GPS, then retry.'],'limit':'No weather-based field decision is possible without a current forecast.'}
    days=weather.get('days') or []; maxt=weather.get('max_temps') or []; probs=weather.get('rain_probs') or []; rain=weather.get('daily_rain_mm') or []
    actions=[]
    hot=[days[i] for i,v in enumerate(maxt) if i<len(days) and v is not None and float(v)>=38]
    wet=[days[i] for i,v in enumerate(rain) if i<len(days) and v is not None and float(v)>=25]
    likely=[days[i] for i,v in enumerate(probs) if i<len(days) and v is not None and float(v)>=70]
    if hot: actions.append({'when':', '.join(hot),'signal':'High daytime temperature forecast','farmer_action':'Check soil moisture at root depth; irrigate only if the crop and soil need it. Move strenuous field work to cooler hours.'})
    if wet: actions.append({'when':', '.join(wet),'signal':'Heavy-rain threshold in forecast','farmer_action':'Clear field drains, postpone fertilizer/spray where runoff or wash-off is likely, and avoid machinery on saturated soil.'})
    if likely: actions.append({'when':', '.join(likely),'signal':'High rain probability','farmer_action':'Recheck the forecast before irrigation, spraying, sowing and fertilizer application.'})
    if not actions: actions.append({'when':'Next 7 days','signal':'No configured threshold alert','farmer_action':'Continue field scouting. Check actual soil moisture and refresh the forecast before operations.'})
    return {'status':'Forecast-based field checklist','location':weather.get('place','Farm location'),'current_temperature_c':weather.get('temp'),'current_humidity_percent':weather.get('humidity'),'forecast_rain_7d_mm':weather.get('forecast_rain_7d'),'actions':actions,'limit':'Weather forecast is not a soil-moisture reading or a seasonal climate normal. Local field conditions can differ.'}


def pest_risk_screen(crop, crop_stage='', humidity=None, recent_rain_mm=None, scouting_percent=None, observed_signs=''):
    try: h=float(humidity) if humidity not in (None,'') else None
    except (TypeError,ValueError): h=None
    try: r=float(recent_rain_mm) if recent_rain_mm not in (None,'') else None
    except (TypeError,ValueError): r=None
    try: s=float(scouting_percent) if scouting_percent not in (None,'') else None
    except (TypeError,ValueError): s=None
    if s is not None and not 0<=s<=100: raise ValueError('Affected-plant percentage must be between 0 and 100.')
    evidence=[]
    if h is not None: evidence.append(f'Recorded relative humidity: {h:g}%')
    if r is not None: evidence.append(f'Recent rainfall entered: {r:g} mm')
    if s is not None: evidence.append(f'Farmer scouting estimate: {s:g}% plants affected')
    if observed_signs: evidence.append('Field signs reported: '+observed_signs[:300])
    if s is not None and s>=20: level='High field-observation concern'
    elif s is not None and s>0: level='Field observation needs follow-up'
    elif h is not None and h>=85 and r is not None and r>=25: level='Weather conditions may favour some fungal problems'
    elif h is not None or r is not None: level='Limited weather screening only'
    else: level='Insufficient evidence'
    actions=['Inspect at least five field locations in a zig-zag path.','Check upper and lower leaf surfaces, stems, growing points and fruits; count affected plants.','Photograph the whole plant, affected area and close-up of the pest or lesion.','Repeat the same scouting method in 2–3 days and note whether damage is spreading.','Use clean tools, remove badly affected material where appropriate, and avoid unnecessary broad-spectrum sprays.']
    if s and s>0: actions.insert(0,'Because damage has been reported, identify the pest/disease before deciding on treatment; ask a KVK/plant clinic if symptoms are spreading.')
    return {'crop':crop,'crop_stage':crop_stage or 'Not supplied','screening_level':level,'evidence_used':evidence or ['No weather or field scouting measurements supplied'],'possible_crop_specific_focus':{'Rice':'blast, planthoppers and stem borer scouting','Maize':'fall armyworm and leaf blight scouting','Tomato':'early blight, fruit borer and whitefly scouting','Cotton':'bollworm and whitefly scouting','Groundnut':'leaf spot and rust scouting'}.get(crop,'Scout locally common pests and diseases for this crop'),
      'farmer_actions':actions,'important_safety':'This is not a confirmed diagnosis, outbreak map or pesticide recommendation. Do not spray from a risk score. Confirm the pest, crop label, registration, dose, PPE and pre-harvest interval with an authorised local adviser.'}


def farmer_language_note(language='en'):
    if str(language).lower().startswith('kn'):
        return {'language':'Kannada','display_note':'ಮುಖ್ಯ ಸಲಹೆ: ನಿಮ್ಮ ಹೊಲದ ನಿಜವಾದ ಮಾಹಿತಿ, ಮಣ್ಣಿನ ಪರೀಕ್ಷೆ ಮತ್ತು ಸ್ಥಳೀಯ ಕೃಷಿ ಇಲಾಖೆಯ ಶಿಫಾರಸಿನ ಆಧಾರದ ಮೇಲೆ ನಿರ್ಧಾರ ತೆಗೆದುಕೊಳ್ಳಿ. ಮಾಹಿತಿ ಇಲ್ಲದಿದ್ದರೆ ಊಹಿಸಿ ಔಷಧಿ ಅಥವಾ ಗೊಬ್ಬರದ ಪ್ರಮಾಣ ನೀಡುವುದಿಲ್ಲ.','format':'ಸರಳ ಕನ್ನಡದಲ್ಲಿ ಹಂತ ಹಂತವಾಗಿ: ಸಮಸ್ಯೆ → ಕಾರಣ → ಈಗ ಮಾಡಬೇಕಾದದ್ದು → ತಪ್ಪಿಸಬೇಕಾದದ್ದು → ಮತ್ತೆ ಪರಿಶೀಲಿಸುವ ದಿನ.'}
    return {'language':'English','display_note':'Make decisions using your actual field observations, soil test and current local agriculture recommendations. If evidence is missing, SmartAgro will ask rather than invent a pesticide or fertilizer dose.','format':'Simple steps: problem → likely reason → what to do now → what to avoid → when to check again.'}
