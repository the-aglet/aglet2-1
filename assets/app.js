(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const keys = {profile:'portal-demo-profile',favorites:'portal-demo-favorites'};
  const get = (key, fallback) => {try {return JSON.parse(sessionStorage.getItem(key)) ?? fallback;} catch {return fallback;}};
  const save = (key, value) => {try {sessionStorage.setItem(key,JSON.stringify(value));} catch {}};
  const cleanName = name => name.trim().replace(/\s+/g,' ');
  const validName = name => /^[a-zA-Z0-9_ -]{3,24}$/.test(name);
  // Keep the landing navigation pinned and track the visible page section.
  if (document.body.classList.contains('welcome-page')) {
    const bar = document.querySelector('.welcome-page .topbar');
    const nav = document.querySelector('.welcome-nav');
    const links = [...(nav?.querySelectorAll('a') || [])];
    const marker = nav?.querySelector('.nav-underline');
    const sections = [
      {id:'play', link:links.find(a=>a.getAttribute('href')==='#play') || links[0]},
      {id:'about', link:links.find(a=>a.getAttribute('href')==='#about')},
      {id:'platforms', link:links.find(a=>a.getAttribute('href')==='#platforms')}
    ].filter(item=>item.link && document.getElementById(item.id));
    const moveMarker = link => {
      if(!link || !marker || !nav) return;
      marker.style.width = link.offsetWidth + 'px';
      marker.style.transform = `translateX(${link.offsetLeft}px)`;
      links.forEach(item=>item.classList.toggle('active',item===link));
    };
    const updateLandingNav = () => {
      bar?.classList.toggle('is-scrolled',window.scrollY>35);
      const probe = window.scrollY + (bar?.offsetHeight || 54) + window.innerHeight*.28;
      let current = sections[0];
      for(const section of sections){
        if(document.getElementById(section.id).offsetTop <= probe) current=section;
      }
      moveMarker(current?.link);
    };
    links.forEach(link=>link.addEventListener('click',()=>moveMarker(link)));
    window.addEventListener('scroll',updateLandingNav,{passive:true});
    window.addEventListener('resize',updateLandingNav);
    requestAnimationFrame(updateLandingNav);
  }
  // The replacement art is supplied by the site owner, not bundled.
  document.querySelectorAll('[data-optional-image]').forEach(img => {
    const hideMissing = () => {
      const item=img.closest('.world-strip a');
      if(item) item.hidden=true;
      else img.hidden=true;
    };
    img.addEventListener('error',hideMissing,{once:true});
    if(img.complete && !img.naturalWidth) hideMissing();
  });
  if ($('loginForm')) {
    const api = async (url, payload) => {
      const res = await fetch(url, {method:'POST', credentials:'same-origin',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
      let data = {};
      try {data = await res.json();} catch {}
      if (!res.ok) throw new Error(data.error || 'Something went wrong. Try again.');
      return data;
    };
    const busy = (form, on) => form.querySelectorAll('button').forEach(b => {b.disabled = on;});
    const done = user => {
      try {sessionStorage.setItem('aglet-user', user.username);} catch {}
      location.assign('/home');
    };
    $('loginForm').addEventListener('submit', async e => {
      e.preventDefault();
      $('loginError').textContent='';
      const name=cleanName($('loginUser').value),pw=$('loginPassword').value;
      if (!validName(name)) {$('loginError').textContent='Use 3–24 letters, numbers, spaces, hyphens or underscores.';return;}
      busy(e.target,true);
      try {done((await api('/api/login',{username:name,password:pw})).user);}
      catch(err) {$('loginError').textContent=err.message;$('loginPassword').value='';busy(e.target,false);}
    });
    $('signupForm').addEventListener('submit',async e=>{
      e.preventDefault();
      $('signupError').textContent='';
      const name=cleanName($('registerUser').value),password=$('registerPassword').value;
      if(!validName(name)) {$('signupError').textContent='Choose a username with 3–24 letters, numbers, spaces, hyphens or underscores.';return;}
      if(password.length<8) {$('signupError').textContent='Use a password of at least 8 characters.';return;}
      if(password!==$('confirmPassword').value) {$('signupError').textContent='The passwords do not match.';return;}
      const gender=document.querySelector('input[name="gender"]:checked')?.value || 'unspecified';
      busy(e.target,true);
      try {done((await api('/api/register',{username:name,password,gender})).user);}
      catch(err) {$('signupError').textContent=err.message;busy(e.target,false);}
    });
    $('guestButton').addEventListener('click', async e => {
      const btn = e.currentTarget;
      $('guestError').textContent = '';
      btn.disabled = true;
      try {done((await api('/api/guest', {})).user);}
      catch(err) {$('guestError').textContent = err.message; btn.disabled = false;}
    });
    $('privacyButton').addEventListener('click',()=>$('privacyDialog').showModal());
    return;
  }
})();
