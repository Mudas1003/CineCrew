import { initializeApp } from 'firebase/app';
import { getAuth, GoogleAuthProvider } from 'firebase/auth';
const config = {apiKey:import.meta.env.VITE_FIREBASE_API_KEY,authDomain:'cinecrew-95dda.firebaseapp.com',projectId:'cinecrew-95dda',appId:import.meta.env.VITE_FIREBASE_APP_ID};
export const auth = getAuth(initializeApp(config));
export const provider = new GoogleAuthProvider();
