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
