# =====================================================================
# core/background.py  -  run slow work without freezing the window
# =====================================================================
# THE PROBLEM
# A window can only redraw itself while the program is not busy. If Delta
# waited 10 seconds for an AI model to answer, the pet would freeze for
# 10 seconds.
#
# THE FIX
# Slow jobs (talking to Ollama, searching the disk...)
# run on a separate "worker thread", which is like a second worker doing a
# job on the side. When the job is done, its result is handed back to the
# main program, which then updates the screen.
#
# HOW TO USE IT
#     def slow_job():                   # runs on the worker thread
#         return download_something()   # don't touch any widgets in here!
#
#     def when_done(result, error):     # runs back on the main thread
#         if error:  show the error
#         else:      use the result
#
#     run_in_background(slow_job, when_done)
#
# `error` is None when the job worked, otherwise a short text saying what
# went wrong. That is everything you need to know to use this file.
#
# HOW THE RESULT GETS BACK
# Only the main thread may touch the screen, so a worker thread can't
# update the pet itself. Instead there is ONE "dispatcher" object, made
# on the main thread. Each job gets a number (like a coat-check ticket).
# When a job finishes, it sends (number, result, error) to the dispatcher.
# Qt delivers that message on the main thread, and the dispatcher calls
# the when_done function that belongs to that number.
# =====================================================================

import itertools

from PySide6.QtCore import QObject, Qt, QThreadPool, Signal, Slot

job_numbers = itertools.count(1)    # hands out 1, 2, 3, ... one number per job
dispatcher = None                    # made by the first run_in_background call


class Dispatcher(QObject):
    # Carries results from worker threads back to the main thread.

    # The signal a finished job sends: (job number, result, error text).
    finished = Signal(int, object, object)

    def __init__(self):
        # Sets up the list of waiting jobs and connects the signal.

        # Step 1: set up the Qt part of this object (needed for signals).
        super().__init__()

        # Step 2: job number -> the when_done function to call later.
        self.waiting = {}

        # Step 3: connect the signal to deliver_result as a QUEUED
        #         connection. That means: when a worker thread sends the
        #         signal, Qt puts it in the main thread's to-do queue, so
        #         deliver_result runs on the main thread.
        self.finished.connect(self.deliver_result, Qt.ConnectionType.QueuedConnection)

    @Slot(int, object, object)
    def deliver_result(self, number, result, error):
        # Runs on the main thread: hands a finished job's result to its
        # when_done function.

        # Step 1: find (and remove) the when_done function for this job number.
        on_done = self.waiting.pop(number, None)

        # Step 2: call it, if the job had one.
        if on_done is not None:
            on_done(result, error)


def run_in_background(work, on_done=None):
    # Runs work() on a worker thread, then calls on_done(result, error)
    # back on the main thread when it's finished.
    global dispatcher

    # Step 1: make the dispatcher the first time this is used.
    if dispatcher is None:
        dispatcher = Dispatcher()

    # Step 2: give this job its ticket number, and remember its on_done.
    number = next(job_numbers)
    if on_done is not None:
        dispatcher.waiting[number] = on_done

    # Step 3: the function the worker thread will run.
    def job():
        # Runs on the worker thread: does the work and sends back the result.

        # Step 3a: do the work. If it fails, send the problem back as text.
        try:
            result = work()
            error = None
        except Exception as problem:
            result = None
            error = str(problem) or type(problem).__name__

        # Step 3b: send (number, result, error) to the dispatcher.
        try:
            dispatcher.finished.emit(number, result, error)
        except RuntimeError:
            pass          # Delta is closing; nobody is listening any more

    # Step 4: hand the job to Qt's shared pool of worker threads.
    QThreadPool.globalInstance().start(job)
