                cv2.imshow('Gesture Controller', image)
                if (cv2.waitKey(5) & 0xFF) in (13, 27, ord('q')):
                    break

        GestureController.gc_mode = 0
        if Controller.grabflag:
            pyautogui.mouseUp(button='left')
            Controller.grabflag = False
        GestureController.cap.release()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    GestureController().start()
