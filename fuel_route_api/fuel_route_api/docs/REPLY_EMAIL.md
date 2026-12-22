**Subject:** Re: Backend Django Engineer | Assessment - Submission

Hi Ena,

Thank you for the opportunity. Please find my submission for the Backend Django Engineer assessment:

* **GitHub:** <GITHUB_REPO_LINK>
* **Loom walkthrough (≈5 min):** <LOOM_LINK>

**What I built:** a Django 6.1 / DRF API that takes a start and finish location in the USA and returns the route (GeoJSON plus an interactive map link), the cost-optimal fuel stops for a 500-mile range, and the total fuel spend at 10 mpg using the supplied price list.

**Highlights**
* **One external call per request.** City inputs resolve from an offline gazetteer and routing uses a single free OSRM call; repeat requests are served from cache with zero calls.
* **Fast.** Stations are held in memory and matched to the route with a KD-tree. Planning a coast-to-coast trip takes under 50 ms locally, excluding the OSRM round-trip.
* **Provably optimal stops.** The refuelling algorithm is verified against an exhaustive search on 250 random cases, with 22 automated tests overall.
* **Realistic output.** A small price tolerance and minimum-purchase rule remove token 1-gallon stops (cutting stops by about a third for roughly 0.1-0.3% extra cost); both are configurable.

**Assumption to flag:** the CSV has no coordinates, so stations are placed at their city centroid. This is documented in the README, and street-level geocoding would be a contained change in the import command.

I'm happy to walk through any part of the design. Thanks again for your time.

Best regards,
<Your Name>
