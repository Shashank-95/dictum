// Shared behaviour: nav border on scroll, reveal on scroll.
(function(){
  var nav = document.getElementById('nav');
  if (nav) { var f = function(){ nav.classList.toggle('scrolled', scrollY > 8); }; f(); addEventListener('scroll', f, {passive:true}); }
  var items = document.querySelectorAll('.reveal');
  if (!('IntersectionObserver' in window)) { items.forEach(function(el){ el.classList.add('in'); }); return; }
  var io = new IntersectionObserver(function(entries){
    entries.forEach(function(e){ if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
  }, {rootMargin:'0px 0px -8% 0px'});
  items.forEach(function(el, i){ el.style.transitionDelay = (i % 4) * 70 + 'ms'; io.observe(el); });
})();

// Counts a visit once per tab session, with where it came from.
(function(){
  try {
    if (sessionStorage.getItem('dictum_visit')) return;
    sessionStorage.setItem('dictum_visit', '1');
    var q = new URLSearchParams(location.search);
    var body = JSON.stringify({ page: location.pathname, ref: document.referrer,
      utm: { source: q.get('utm_source'), medium: q.get('utm_medium'), campaign: q.get('utm_campaign') },
      screen: screen.width + 'x' + screen.height });
    if (!(navigator.sendBeacon && navigator.sendBeacon('/api/visit', new Blob([body], {type:'application/json'}))))
      fetch('/api/visit', {method:'POST', body: body, keepalive: true, headers: {'Content-Type':'application/json'}});
  } catch (e) {}
})();
