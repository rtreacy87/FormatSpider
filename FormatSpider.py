import scrapy
import json
import re
from urllib.parse import urlparse
from scrapy.crawler import CrawlerProcess
from scrapy.downloadermiddlewares.offsite import OffsiteMiddleware
from datetime import datetime

# ANSI color codes
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

class CustomOffsiteMiddleware(OffsiteMiddleware):
    def should_follow(self, request, spider):
        if not self.host_regex:
            return True
        # This modification allows domains with ports
        host = urlparse(request.url).netloc.split(':')[0]
        return bool(self.host_regex.search(host))

class WebReconSpider(scrapy.Spider):
    name = 'ReconSpider'
    
    def __init__(self, start_url, *args, **kwargs):
        super(WebReconSpider, self).__init__(*args, **kwargs)
        self.start_urls = [start_url]
        self.allowed_domains = [urlparse(start_url).netloc.split(':')[0]]
        self.visited_urls = set()
        self.results = {
            'emails': set(),
            'links': set(),
            'external_files': set(),
            'js_files': set(),
            'form_fields': set(),
            'images': set(),
            'videos': set(),
            'audio': set(),
            'comments': set(),
        }
        
    def parse(self, response):
        self.visited_urls.add(response.url)

        # Only process text responses
        if response.headers.get('Content-Type', '').decode('utf-8').startswith('text'):
            # Extract emails
            emails = set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', response.text))
            self.results['emails'].update(emails)
        
            # Extract links
            links = response.css('a::attr(href)').getall()
            for link in links:
                if link.startswith('mailto:'):
                    continue
                parsed_link = urlparse(link)
                if not parsed_link.scheme:
                    link = response.urljoin(link)
                if urlparse(link).netloc == urlparse(response.url).netloc:
                    if link not in self.visited_urls:
                        yield response.follow(link, callback=self.parse)
                self.results['links'].add(link)
        
            # Extract external files (CSS, PDFs, etc.)
            external_files = response.css('link::attr(href), a::attr(href)').re(r'.*\.(css|pdf|docx?|xlsx?)$')
            for ext_file in external_files:
                self.results['external_files'].add(response.urljoin(ext_file))
        
            # Extract JS files
            js_files = response.css('script::attr(src)').getall()
            for js_file in js_files:
                self.results['js_files'].add(response.urljoin(js_file))
        
            # Extract form fields
            form_fields = response.css('input::attr(name), textarea::attr(name), select::attr(name)').getall()
            self.results['form_fields'].update(form_fields)
        
            # Extract images
            images = response.css('img::attr(src)').getall()
            for img in images:
                self.results['images'].add(response.urljoin(img))
        
            # Extract videos
            videos = response.css('video::attr(src), source::attr(src)').getall()
            for video in videos:
                self.results['videos'].add(response.urljoin(video))
        
            # Extract audio
            audio = response.css('audio::attr(src), source::attr(src)').getall()
            for aud in audio:
                self.results['audio'].add(response.urljoin(aud))
            
            # Extract comments
            comments = response.xpath('//comment()').getall()
            self.results['comments'].update(comments)
        else:
            # For non-text responses, just collect the URL
            self.results['external_files'].add(response.url)
        
        self.log(f"Processed {response.url}")

    def closed(self, reason):
        self.log("Crawl finished, generating reports.")
        
        # Convert sets to lists for JSON serialization
        results_json = {}
        for key in self.results:
            results_json[key] = sorted(list(self.results[key]))
        
        # Save JSON report
        with open('results.json', 'w') as f:
            json.dump(results_json, f, indent=4)
        
        # Generate human-readable report
        self._generate_readable_report(results_json)
        
        self.log(f"Results saved to results.json and results_report.txt")
    
    def _generate_readable_report(self, results_json):
        """Generate a human-readable text report"""
        with open('results_report.txt', 'w') as f:
            # Header
            f.write("=" * 80 + "\n")
            f.write("WEB RECONNAISSANCE SPIDER - SCAN REPORT\n")
            f.write("=" * 80 + "\n")
            f.write(f"Scan Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Target URL: {self.start_urls[0]}\n")
            f.write(f"Pages Crawled: {len(self.visited_urls)}\n")
            f.write("=" * 80 + "\n\n")
            
            # Summary Statistics
            f.write("SUMMARY STATISTICS\n")
            f.write("-" * 80 + "\n")
            f.write(f"  • Emails Found:        {len(results_json['emails'])}\n")
            f.write(f"  • Links Discovered:    {len(results_json['links'])}\n")
            f.write(f"  • External Files:      {len(results_json['external_files'])}\n")
            f.write(f"  • JavaScript Files:    {len(results_json['js_files'])}\n")
            f.write(f"  • Form Fields:         {len(results_json['form_fields'])}\n")
            f.write(f"  • Images:              {len(results_json['images'])}\n")
            f.write(f"  • Videos:              {len(results_json['videos'])}\n")
            f.write(f"  • Audio Files:         {len(results_json['audio'])}\n")
            f.write(f"  • HTML Comments:       {len(results_json['comments'])}\n")
            f.write("\n")
            
            # Detailed sections
            sections = [
                ("EMAIL ADDRESSES", 'emails'),
                ("DISCOVERED LINKS", 'links'),
                ("EXTERNAL FILES (CSS, PDF, DOCS)", 'external_files'),
                ("JAVASCRIPT FILES", 'js_files'),
                ("FORM FIELDS", 'form_fields'),
                ("IMAGES", 'images'),
                ("VIDEOS", 'videos'),
                ("AUDIO FILES", 'audio'),
                ("HTML COMMENTS", 'comments'),
            ]
            
            for title, key in sections:
                items = results_json[key]
                f.write("=" * 80 + "\n")
                f.write(f"{title} ({len(items)})\n")
                f.write("=" * 80 + "\n")
                
                if items:
                    for idx, item in enumerate(items, 1):
                        # Truncate very long items
                        display_item = item if len(item) <= 120 else item[:117] + "..."
                        f.write(f"{idx:4d}. {display_item}\n")
                else:
                    f.write("  (none found)\n")
                f.write("\n")
            
            # Footer
            f.write("=" * 80 + "\n")
            f.write("END OF REPORT\n")
            f.write("=" * 80 + "\n")

def run_crawler(start_url):
    print(f"\n{Colors.HEADER}{'=' * 80}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}         WEB RECONNAISSANCE SPIDER{Colors.ENDC}")
    print(f"{Colors.HEADER}{'=' * 80}{Colors.ENDC}\n")
    print(f"{Colors.CYAN}Target URL:{Colors.ENDC} {start_url}")
    print(f"{Colors.CYAN}Start Time:{Colors.ENDC} {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{Colors.YELLOW}Status:{Colors.ENDC} Initializing crawler...\n")
    
    process = CrawlerProcess(settings={
        'LOG_LEVEL': 'INFO',
        'DOWNLOADER_MIDDLEWARES': {
            '__main__.CustomOffsiteMiddleware': 500,
        }
    })
    process.crawl(WebReconSpider, start_url=start_url)
    process.start()
    
    print(f"\n{Colors.GREEN}{Colors.BOLD}✓ Crawl Complete!{Colors.ENDC}")
    print(f"{Colors.GREEN}{'=' * 80}{Colors.ENDC}")
    print(f"\n{Colors.CYAN}Results saved to:{Colors.ENDC}")
    print(f"  • {Colors.BOLD}results.json{Colors.ENDC} - Machine-readable JSON format")
    print(f"  • {Colors.BOLD}results_report.txt{Colors.ENDC} - Human-readable text report")
    print(f"\n{Colors.YELLOW}Tip:{Colors.ENDC} Run 'cat results_report.txt' to view the summary\n")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="ReconSpider - Web Reconnaissance Crawler",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ReconSpider.py http://example.com
  python ReconSpider.py https://target.htb:8080

Output:
  - results.json: Machine-readable JSON format
  - results_report.txt: Human-readable text report
        """
    )
    parser.add_argument("start_url", help="The starting URL for the web crawler")
    args = parser.parse_args()
    
    run_crawler(args.start_url)
