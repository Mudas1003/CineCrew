import {useEffect,useState} from 'react';
import {onAuthStateChanged,signInWithPopup,signOut} from 'firebase/auth';
import {auth,provider} from './firebase';
import App from './App';
import './auth.css';
export default function AuthGate(){
 const [session,S]=useState(null),[busy,B]=useState(true),[error,E]=useState('');
 useEffect(()=>onAuthStateChanged(auth,async user=>{B(true);S(null);try{if(user){const r=await fetch('/api/session/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:await user.getIdToken()})});if(!r.ok)throw Error('Backend login failed');const s=await r.json();const w=await fetch('/api/session/workspace');if(!w.ok)throw Error('Workspace unavailable');S({...s,user,workspace:await w.json()});}}catch(e){E(e.message)}finally{B(false)}}),[]);
 async function login(){E('');try{await signInWithPopup(auth,provider)}catch(e){E(e.message)}}
 async function logout(){try{const r=await fetch('/api/session/logout',{method:'POST'});if(!r.ok)throw Error('Logout failed');await signOut(auth);S(null)}catch(e){E(e.message)}}
 if(session)return <App key={session.uid} session={session} logout={logout}/>;
 return <main className="cc-login"><section><small> C I N E C R E W </small><h1>Every great film<br/>begins here.</h1><p>Your entire filmmaking journey, in one workspace.</p><button disabled={busy} onClick={login}>{busy?'Connecting…':'Continue with Google'}</button>{error&&<p role="alert">{error}</p>}<footer>FROM THE FIRST IDEA TO THE FINAL TAKE.</footer></section></main>
}
