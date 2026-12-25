// Una sola escena WebGL para toda la aplicación: Safari limita los contextos y la memoria.
import { RoomScene } from './scene.js';

let instance = null;
export const scene = () => (instance ||= new RoomScene());
