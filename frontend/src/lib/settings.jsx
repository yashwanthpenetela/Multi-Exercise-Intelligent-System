import { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api";

const SettingsContext = createContext(null);

function usePersisted(key, initial) {
  const [value, setValue] = useState(() => {
    try { const v = localStorage.getItem(key); return v === null ? initial : JSON.parse(v); } catch { return initial; }
  });
  useEffect(() => { localStorage.setItem(key, JSON.stringify(value)); }, [key, value]);
  return [value, setValue];
}

export function SettingsProvider({ children }) {
  const [modelsInfo, setModelsInfo] = useState(null);
  const [modelsError, setModelsError] = useState(null);
  const [model, setModel] = usePersisted("fv.model", "");
  const [weight, setWeight] = usePersisted("fv.weight", 70);
  const [voice, setVoice] = usePersisted("fv.voice", true);

  useEffect(() => {
    api.models()
      .then((info) => {
        setModelsInfo(info);
        if (!info.models[model]) setModel(info.default || "");
        if (!Object.keys(info.models).length) setModelsError("No trained model found on the server.");
      })
      .catch((e) => setModelsError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const value = { modelsInfo, modelsError, model, setModel, weight, setWeight, voice, setVoice };
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export const useSettings = () => useContext(SettingsContext);
